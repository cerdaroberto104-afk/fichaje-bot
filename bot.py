import discord
from discord.ext import commands
from discord import app_commands
import sqlite3
from datetime import datetime
import os

# ========== LEER VARIABLES DE ENTORNO ==========
TOKEN = os.environ.get('DISCORD_TOKEN')
GUILD_ID = int(os.environ.get('GUILD_ID', '0'))
LOG_CHANNEL_ID = int(os.environ.get('LOG_CHANNEL_ID', '0'))
FICHAJE_CHANNEL_ID = int(os.environ.get('FICHAJE_CHANNEL_ID', '0'))

# Verificar
if not TOKEN or GUILD_ID == 0:
    print("❌ ERROR: Variables de entorno no configuradas")
    exit()

print("✅ Variables cargadas correctamente")
print(f"   Guild ID: {GUILD_ID}")

print("✅ Configuración cargada")
print(f"   Guild ID: {GUILD_ID}")
print(f"   Log Channel: {LOG_CHANNEL_ID}")
print(f"   Fichaje Channel: {FICHAJE_CHANNEL_ID}")

# Configurar el bot
intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = commands.Bot(command_prefix='!', intents=intents)

# Crear base de datos
def init_db():
    conn = sqlite3.connect('fichajes.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS fichajes
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  user_id TEXT,
                  username TEXT,
                  action TEXT,
                  timestamp TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS panel_message
                 (id INTEGER PRIMARY KEY,
                  message_id TEXT,
                  channel_id TEXT)''')
    conn.commit()
    conn.close()

# Vista con botones PERSISTENTE
class FichajeView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
    
    @discord.ui.button(label="🟢 Entrada de Servicio", style=discord.ButtonStyle.success, custom_id="persistent_entrada")
    async def entrada_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.registrar_fichaje(interaction, "Entrada")
    
    @discord.ui.button(label="🔴 Salida de Servicio", style=discord.ButtonStyle.danger, custom_id="persistent_salida")
    async def salida_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.registrar_fichaje(interaction, "Salida")
    
    async def registrar_fichaje(self, interaction: discord.Interaction, action: str):
        user = interaction.user
        timestamp = datetime.now().strftime("%d/%m/%Y %H:%M:%S")
        
        # Guardar en base de datos
        conn = sqlite3.connect('fichajes.db')
        c = conn.cursor()
        c.execute("INSERT INTO fichajes (user_id, username, action, timestamp) VALUES (?, ?, ?, ?)",
                  (str(user.id), str(user), action, timestamp))
        conn.commit()
        conn.close()
        
        # Enviar confirmación al usuario
        await interaction.response.send_message(
            f"✅ **{action}** registrada correctamente.\n⏰ Hora: {timestamp}",
            ephemeral=True
        )
        
        # Enviar log al canal
        log_channel = bot.get_channel(LOG_CHANNEL_ID)
        if log_channel:
            color = discord.Color.green() if action == "Entrada" else discord.Color.red()
            embed = discord.Embed(
                title=f"📋 Fichaje - {action}",
                color=color,
                timestamp=datetime.now()
            )
            embed.add_field(name="👤 Usuario", value=user.mention, inline=True)
            embed.add_field(name="🆔 ID", value=user.id, inline=True)
            embed.add_field(name="⏰ Hora", value=timestamp, inline=False)
            embed.set_thumbnail(url=user.display_avatar.url)
            embed.set_footer(text="Sistema de Fichaje - Inferno Underground Boxing Club")
            
            await log_channel.send(embed=embed)

@bot.event
async def on_ready():
    print(f'✅ Bot conectado como {bot.user}')
    init_db()
    
    bot.add_view(FichajeView())
    
    try:
        synced = await bot.tree.sync(guild=discord.Object(id=GUILD_ID))
        print(f"✅ {len(synced)} comando(s) sincronizado(s)")
    except Exception as e:
        print(f"❌ Error al sincronizar comandos: {e}")
    
    await verificar_panel_fichaje()

async def verificar_panel_fichaje():
    conn = sqlite3.connect('fichajes.db')
    c = conn.cursor()
    c.execute("SELECT message_id, channel_id FROM panel_message WHERE id = 1")
    result = c.fetchone()
    conn.close()
    
    fichaje_channel = bot.get_channel(FICHAJE_CHANNEL_ID)
    
    if not fichaje_channel:
        print("❌ No se encontró el canal de fichaje")
        return
    
    if result:
        message_id, channel_id = result
        try:
            message = await fichaje_channel.fetch_message(int(message_id))
            print("✅ Panel de fichaje ya existe")
            return
        except:
            print("⚠️ Panel anterior no encontrado, creando uno nuevo...")
    
    embed = discord.Embed(
        title="🥊 Sistema de Fichaje",
        description="Registra tu entrada y salida de servicio usando los botones.\n\n**Este panel es permanente.**",
        color=discord.Color.blue()
    )
    embed.add_field(
        name="📝 Instrucciones:",
        value="🟢 **Entrada**: Presiona al comenzar tu turno\n🔴 **Salida**: Presiona al terminar tu turno",
        inline=False
    )
    embed.add_field(
        name="📊 Información:",
        value="• Los fichajes se registran automáticamente\n• Se envían logs al canal de administración\n• Puedes ver tus fichajes con `/misfichajes`",
        inline=False
    )
    embed.set_footer(text="Inferno Underground Boxing Club • Sistema automatizado")
    
    view = FichajeView()
    message = await fichaje_channel.send(embed=embed, view=view)
    
    conn = sqlite3.connect('fichajes.db')
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO panel_message (id, message_id, channel_id) VALUES (1, ?, ?)",
              (str(message.id), str(fichaje_channel.id)))
    conn.commit()
    conn.close()
    
    print(f"✅ Panel de fichaje creado en #{fichaje_channel.name}")

@bot.tree.command(name="resetfichaje", description="Recrea el panel de fichaje (solo admins)", guild=discord.Object(id=GUILD_ID))
@app_commands.default_permissions(administrator=True)
async def reset_fichaje(interaction: discord.Interaction):
    conn = sqlite3.connect('fichajes.db')
    c = conn.cursor()
    c.execute("DELETE FROM panel_message WHERE id = 1")
    conn.commit()
    conn.close()
    
    await interaction.response.send_message("🔄 Recreando panel de fichaje...", ephemeral=True)
    await verificar_panel_fichaje()

@bot.tree.command(name="misfichajes", description="Ver tus últimos 5 fichajes", guild=discord.Object(id=GUILD_ID))
async def mis_fichajes(interaction: discord.Interaction):
    conn = sqlite3.connect('fichajes.db')
    c = conn.cursor()
    c.execute("SELECT action, timestamp FROM fichajes WHERE user_id = ? ORDER BY id DESC LIMIT 5", 
              (str(interaction.user.id),))
    fichajes = c.fetchall()
    conn.close()
    
    if not fichajes:
        await interaction.response.send_message("❌ No tienes fichajes registrados.", ephemeral=True)
        return
    
    embed = discord.Embed(
        title=f"📋 Tus últimos fichajes",
        color=discord.Color.blue()
    )
    
    for action, timestamp in fichajes:
        emoji = "🟢" if action == "Entrada" else "🔴"
        embed.add_field(name=f"{emoji} {action}", value=timestamp, inline=False)
    
    await interaction.response.send_message(embed=embed, ephemeral=True)

@bot.tree.command(name="fichajesdeldia", description="Ver todos los fichajes de hoy (solo admins)", guild=discord.Object(id=GUILD_ID))
@app_commands.default_permissions(administrator=True)
async def fichajes_del_dia(interaction: discord.Interaction):
    hoy = datetime.now().strftime("%d/%m/%Y")
    
    conn = sqlite3.connect('fichajes.db')
    c = conn.cursor()
    c.execute("SELECT username, action, timestamp FROM fichajes WHERE timestamp LIKE ? ORDER BY id DESC", 
              (f"{hoy}%",))
    fichajes = c.fetchall()
    conn.close()
    
    if not fichajes:
        await interaction.response.send_message("❌ No hay fichajes registrados hoy.", ephemeral=True)
        return
    
    embed = discord.Embed(
        title=f"📊 Fichajes del día {hoy}",
        color=discord.Color.gold()
    )
    
    texto = ""
    for username, action, timestamp in fichajes:
        emoji = "🟢" if action == "Entrada" else "🔴"
        texto += f"{emoji} **{username}** - {action} - {timestamp}\n"
    
    embed.description = texto
    embed.set_footer(text=f"Total de fichajes: {len(fichajes)}")
    
    await interaction.response.send_message(embed=embed, ephemeral=True)

print("🚀 Iniciando bot...")
bot.run(TOKEN)