import discord
from discord.ext import commands
from discord import app_commands
from discord.utils import utcnow, format_dt
from config import TOKEN, RAFFLE_CHANNEL
import random
import logging
import logging.handlers
import datetime
import time
import sqlite3
from pathlib import Path
import re
import asyncio

class RaffleView(discord.ui.View):

    def __init__(self, embed, timeout, excluded_winners=None):
        self.userList = []
        self.embed = embed
        self.original_msg = None
        self.excluded_winners = excluded_winners or []
        self.users = 0 
        super().__init__(timeout=timeout)
    
    async def disable_all_items(self, interaction: discord.Interaction, time_end: datetime.datetime):
        for item in self.children:
            if item.label != "🔄 Reraffle":
                item.disabled = True
        self.embed.set_field_at(0, name="Time Left:", value=f"Ended {format_dt(time_end, style='R')}.", inline=True)
        channel = interaction.channel
        msg = channel.get_partial_message(self.original_msg.id)
        await msg.edit(embed=self.embed, view=self)
    
    async def disable_all_items_text(self, ctx, time_end: datetime.datetime):
        for item in self.children:
            if item.label != "🔄 Reraffle":
                item.disabled = True
        self.embed.set_field_at(0, name="Time Left:", value=f"Ended {format_dt(time_end, style='R')}.", inline=True)
        await self.original_msg.edit(embed=self.embed, view=self)
    
    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        # Skip all checks for reraffle button - it handles its own authorization
        # All validation for Enter Raffle button is now handled in the entered() method
        return True

    @discord.ui.button(label="🎉 Enter Raffle", style=discord.ButtonStyle.primary)
    async def entered(self, interaction: discord.Interaction, button: discord.ui.Button):
        # Check if user is in lockout
        cursor.execute(f''' SELECT lockout FROM raffle
                            WHERE discord_id = "{interaction.user.mention}";''')
        lockout_result = cursor.fetchone()
        
        if lockout_result and lockout_result > int(time.time()):
            lockout_time = datetime.datetime.fromtimestamp(lockout_result)
            emb = discord.Embed(
                description=f"You cannot join a raffle until {format_dt(lockout_time, 'f')} (7 day cooldown after winning)!",
                color=16711680
            )
            await interaction.response.send_message(embed=emb, ephemeral=True)
            return
        
        # Check if user has sent a message in the designated channel in last 24 hours
        raffle_channel = None
        for channel in interaction.guild.channels:
            if channel.name == raffle_channel_name:
                raffle_channel = channel
                break
        
        if not raffle_channel:
            emb = discord.Embed(
                description=f"The raffle channel #{raffle_channel_name} was not found!",
                color=16711680
            )
            await interaction.response.send_message(embed=emb, ephemeral=True)
            return
        
        # Check if user already entered
        if interaction.user.mention in self.userList:
            cursor.execute(f''' SELECT tickets FROM raffle
                                WHERE discord_id = "{interaction.user.mention}";''')
            tickets = cursor.fetchone()
            if tickets:
                emb = discord.Embed(
                    description=f"You already entered with {tickets} tickets!",
                    color=16711680
                )
                await interaction.response.send_message(embed=emb, ephemeral=True)
                return
        
        # Check if user has posted in the last 24 hours
        twenty_four_hours_ago = datetime.datetime.now(datetime.UTC) - datetime.timedelta(hours=24)
        
        # Search through recent messages in the raffle channel
        has_recent_message = False
        async for message in raffle_channel.history(after=twenty_four_hours_ago, limit=1000):
            if message.author.id == interaction.user.id:
                has_recent_message = True
                break
        
        if not has_recent_message:
            emb = discord.Embed(
                description=f"You need to have sent a message in #{raffle_channel_name} within the last 24 hours to enter!",
                color=16711680
            )
            await interaction.response.send_message(embed=emb, ephemeral=True)
            return
            
        # UPSERT user into db
        cursor.execute(f''' INSERT INTO raffle(discord_id, username, tickets, lockout)
                            VALUES("{interaction.user.mention}", "{interaction.user.name}", '1', '-1')
                            ON CONFLICT(discord_id) DO UPDATE SET
                            tickets = tickets + 1;''')
        connection.commit()

        # Select ticket
        cursor.execute(f''' SELECT tickets FROM raffle
                            WHERE discord_id = "{interaction.user.mention}";''')
        tickets = cursor.fetchone()
        for _ in range(tickets):
            self.userList.append(interaction.user.mention)
        self.users += 1
        self.embed.set_field_at(1, name="Entrants:", value=f"{self.users}", inline=True)
        await interaction.response.edit_message(embed=self.embed)
        await interaction.followup.send(f'You entered with {tickets} tickets!', ephemeral=True)

    @discord.ui.button(label="🔄 Reraffle", style=discord.ButtonStyle.secondary, disabled=True)
    async def reraffle(self, interaction: discord.Interaction, button: discord.ui.Button):
        # Check if user has permission to use reraffle
        if not await has_authorized_role(interaction.user, interaction.guild):
            emb = discord.Embed(
                description="You don't have permission to use this command!",
                color=16711680
            )
            await interaction.response.send_message(embed=emb, ephemeral=True)
            return
            
        if not self.userList:
            emb = discord.Embed(
                description="No one entered the raffle!",
                color=16711680
            )
            await interaction.response.send_message(embed=emb, ephemeral=True)
            return
        
        # Filter out excluded winners from the weighted userList
        available_users = [user for user in self.userList if user not in self.excluded_winners]
        
        if not available_users:
            emb = discord.Embed(
                description="No eligible users left for reraffle!",
                color=16711680
            )
            await interaction.response.send_message(embed=emb, ephemeral=True)
            return
        
        # Pick new winner using weighted random selection (same as initial selection)
        new_winner = random.choice(available_users)
        self.excluded_winners.append(new_winner)
        
        # Set 7-day lockout and reset tickets for new winner
        seven_days_lockout = int(time.time() + (7 * 24 * 60 * 60))
        cursor.execute(f''' UPDATE raffle
                            SET lockout = {seven_days_lockout}, tickets = 0
                            WHERE discord_id = '{new_winner}';''')
        connection.commit()
        
        # Update embed with new winner
        winner_field_index = None
        for i, field in enumerate(self.embed.fields):
            if field.name == "Winner:":
                winner_field_index = i
                break
        
        if winner_field_index is not None:
            self.embed.set_field_at(winner_field_index, name="Winner:", value=new_winner, inline=True)
        else:
            self.embed.add_field(name="Winner:", value=new_winner, inline=True)
        
        await interaction.response.edit_message(embed=self.embed, view=self)
        
        # Get winner's latest message from the raffle channel
        raffle_channel = None
        for channel in interaction.guild.channels:
            if channel.name == raffle_channel_name:
                raffle_channel = channel
                break
        
        winner_message = None
        winner_user_id = int(new_winner.strip('<@!>'))
        
        if raffle_channel:
            # Look for the winner's latest message in the channel
            twenty_four_hours_ago = datetime.datetime.now(datetime.UTC) - datetime.timedelta(hours=24)
            async for message in raffle_channel.history(after=twenty_four_hours_ago, limit=1000):
                if message.author.id == winner_user_id:
                    winner_message = message
                    break
        
        # Announce new winner with their message
        if winner_message:
            await interaction.followup.send(f"🎉 New winner: {new_winner}!\n\n{winner_message.content}")
        else:
            await interaction.followup.send(f"🎉 New winner: {new_winner}!")

intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix='>', intents=intents)

# Discord Bot Logging
logger = logging.getLogger('discord')
logger.setLevel(logging.DEBUG)
logging.getLogger('discord.http').setLevel(logging.INFO)

handler = logging.handlers.RotatingFileHandler(
    filename='discord.log',
    encoding='utf-8',
    maxBytes=32 * 1024 * 1024,  # 32 MiB
    backupCount=5,  # Rotate through 5 files
)
dt_fmt = '%Y-%m-%d %H:%M:%S'
formatter = logging.Formatter('[{asctime}] [{levelname:<8}] {name}: {message}', dt_fmt, style='{')
handler.setFormatter(formatter)
logger.addHandler(handler)

# Raffle Database Initialization
# Connect to the SQLite database (or create it if it doesn't exist)
connection = sqlite3.connect('userData.db')
connection.row_factory = lambda cursor, row: row[0]

# Create a cursor object using the connection
cursor = connection.cursor()

# Create a table for raffle entries
cursor.execute('''
CREATE TABLE IF NOT EXISTS raffle (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    discord_id TEXT UNIQUE,
    username TEXT,
    tickets INTEGER,
    lockout INTEGER DEFAULT -1
)
''')

# Add lockout column to existing table if it doesn't exist
try:
    cursor.execute('''
    ALTER TABLE raffle ADD COLUMN lockout INTEGER DEFAULT -1
    ''')
    connection.commit()
except sqlite3.OperationalError:
    # Column already exists
    pass

# Store the raffle channel name and authorized roles
raffle_channel_name = RAFFLE_CHANNEL
authorized_roles = []  # Start with no authorized roles - only admins can use commands initially
ping_role_name = None  # Role to ping when raffles start

def has_authorized_role(user):
    """Check if user has any of the authorized roles"""
    # Administrator always has access
    if user.guild_permissions.administrator:
        return True
    
    # If no authorized roles are set, only admins can use commands
    if not authorized_roles:
        return False
    
    # Check if user has any authorized role
    user_roles = [role.name for role in user.roles]
    return any(role in authorized_roles for role in user_roles)

@bot.event
async def on_ready():
    print("Bot is up and running!")
    try:
        # For faster testing, sync to current guild only (remove guild=discord.Object(id=YOUR_GUILD_ID) for global sync)
        # Replace YOUR_GUILD_ID with your server's ID for instant updates during development
        synced = await bot.tree.sync()  # Global sync (slower)
        # synced = await bot.tree.sync(guild=discord.Object(id=YOUR_GUILD_ID))  # Guild-specific sync (faster)
        print(f"Synced {len(synced)} command(s)")
        await bot.change_presence(activity=discord.Game(name="Raffle Bot"))
    except Exception as e:
        print(e)

@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.MissingRequiredArgument):
        await ctx.send(error)
    else:
        await ctx.send(error)

@bot.command()
async def ping(ctx):
    """Test if bot is responsive (Authorized roles only)"""
    if not has_authorized_role(ctx.author):
        await ctx.send("You don't have permission to use this command!")
        return
    await ctx.send('pong')

@bot.command()
async def set_authorized_roles(ctx, *, roles: str):
    """Set which roles can use bot commands (Admin only)"""
    if not ctx.author.guild_permissions.administrator:
        await ctx.send("You need administrator permissions to use this command!")
        return
    
    global authorized_roles
    # Parse the roles string - split by comma and clean up
    role_inputs = [role.strip() for role in roles.split(",") if role.strip()]
    
    if not role_inputs:
        await ctx.send("Please provide at least one role name!")
        return
    
    # Process each role input (handle mentions and names)
    new_roles = []
    invalid_roles = []
    
    for role_input in role_inputs:
        target_role = None
        
        # Handle role mentions
        if role_input.startswith('<@&') and role_input.endswith('>'):
            role_id = role_input[3:-1]
            try:
                target_role = ctx.guild.get_role(int(role_id))
            except ValueError:
                pass
        
        # If not a mention, try to find by name
        if target_role is None:
            for role in ctx.guild.roles:
                if role.name.lower() == role_input.lower():
                    target_role = role
                    break
        
        if target_role:
            new_roles.append(target_role.name)
        else:
            invalid_roles.append(role_input)
    
    if invalid_roles:
        await ctx.send(f"The following roles do not exist: {', '.join(invalid_roles)}\nYou can mention roles (@rolename) or type exact role names.")
        return
    
    authorized_roles = new_roles
    await ctx.send(f"Authorized roles updated to: {', '.join(authorized_roles)}")

@bot.command()
async def clear_authorized_roles(ctx):
    """Clear all authorized roles, making only admins able to use commands (Admin only)"""
    if not ctx.author.guild_permissions.administrator:
        await ctx.send("You need administrator permissions to use this command!")
        return
    
    global authorized_roles
    authorized_roles = []
    await ctx.send("All authorized roles cleared.")

@bot.command()
async def view_authorized_roles(ctx):
    """View which roles can use bot commands"""
    if not has_authorized_role(ctx.author):
        await ctx.send("You don't have permission to use this command!")
        return
    
    if authorized_roles:
        await ctx.send(f"Current authorized roles: {', '.join(authorized_roles)}")
    else:
        await ctx.send("No authorized roles set. Only administrators can use bot commands. Use `>set_authorized_roles <roles>` to add some.")

@bot.command()
async def set_ping_role(ctx, *, role_input: str = None):
    """Set the role to ping when raffles start (Authorized roles only)"""
    if not has_authorized_role(ctx.author):
        await ctx.send("You don't have permission to use this command!")
        return
    
    global ping_role_name
    
    if role_input is None or role_input.lower() == "none":
        ping_role_name = None
        await ctx.send("Ping role disabled. No role will be pinged when raffles start.")
        return
    
    # Handle role mentions or role names
    target_role = None
    
    # Try to find role by mention first
    if role_input.startswith('<@&') and role_input.endswith('>'):
        role_id = role_input[3:-1]
        try:
            target_role = ctx.guild.get_role(int(role_id))
        except ValueError:
            pass
    
    # If not a mention, try to find by name
    if target_role is None:
        for role in ctx.guild.roles:
            if role.name.lower() == role_input.lower():
                target_role = role
                break
    
    if target_role is None:
        await ctx.send(f"Role '{role_input}' does not exist! You can mention the role (@rolename) or type the exact role name.")
        return
    
    ping_role_name = target_role.name
    await ctx.send(f"Ping role set to '{target_role.name}'. This role will be pinged when raffles start.")

@bot.command()
async def view_ping_role(ctx):
    """View the current ping role setting (Authorized roles only)"""
    if not has_authorized_role(ctx.author):
        await ctx.send("You don't have permission to use this command!")
        return
    
    if ping_role_name:
        await ctx.send(f"Current ping role: '{ping_role_name}'")
    else:
        await ctx.send("No ping role set. Use `>set_ping_role <role_name>` to set one.")

@bot.command()
async def set_raffle_channel(ctx, channel_name: str):
    """Set the channel name for raffle eligibility requirement"""
    if not has_authorized_role(ctx.author):
        await ctx.send("You don't have permission to use this command!")
        return
    
    global raffle_channel_name
    # Check if channel exists
    channel_exists = False
    for channel in ctx.guild.channels:
        if channel.name == channel_name:
            channel_exists = True
            break
    
    if not channel_exists:
        await ctx.send(f"Channel #{channel_name} does not exist!")
        return
    
    raffle_channel_name = channel_name
    await ctx.send(f"Raffle channel set to #{channel_name}. Users must have sent a message there in the last 24 hours to enter raffles.")

@bot.command()
async def view_raffle_db(ctx, user: discord.Member = None):
    """View raffle database entries"""
    if not has_authorized_role(ctx.author):
        await ctx.send("You don't have permission to use this command!")
        return
    
    if user is None:
        user = ctx.author
    
    cursor.row_factory = None
    cursor.execute(f''' SELECT * FROM raffle WHERE discord_id = '{user.mention}' ''')
    result = cursor.fetchone()
    cursor.row_factory = lambda cursor, row: row[0]
    
    em = discord.Embed(title=f'Raffle Database - {user.display_name}')
    if result:
        lockout_text = "None"
        if result[4] and result[4] > int(time.time()):
            lockout_time = datetime.datetime.fromtimestamp(result[4])
            lockout_text = f"Until {format_dt(lockout_time, 'f')}"
        elif result[4] and result[4] > 0:
            lockout_text = "Expired"
            
        em.add_field(name="Database Entry", 
                    value=f"ID: {result[0]}\nDiscord: {result[1]}\nUsername: {result[2]}\nTickets: {result[3]}\nLockout: {lockout_text}", 
                    inline=False)
    else:
        em.add_field(name="Database Entry", value="No entry found", inline=False)
    
    await ctx.send(embed=em)

@bot.command()
async def edit_raffle_tickets(ctx, user: discord.Member, tickets: int):
    """Edit a user's raffle tickets"""
    if not has_authorized_role(ctx.author):
        await ctx.send("You don't have permission to use this command!")
        return
    
    if tickets < 0:
        await ctx.send("Tickets cannot be negative!")
        return
    
    # Insert or update user's tickets
    cursor.execute(f''' INSERT INTO raffle(discord_id, username, tickets, lockout)
                        VALUES("{user.mention}", "{user.name}", "{tickets}", "-1")
                        ON CONFLICT(discord_id) DO UPDATE SET
                        tickets = {tickets};''')
    connection.commit()
    
    em = discord.Embed(title="Raffle Database Updated")
    em.add_field(name="Success", value=f"Set {user.display_name}'s tickets to {tickets}", inline=False)
    await ctx.send(embed=em)

@bot.command()
async def clear_lockout(ctx, user: discord.Member):
    """Clear a user's raffle lockout (Authorized roles only)"""
    if not has_authorized_role(ctx.author):
        await ctx.send("You don't have permission to use this command!")
        return
    
    cursor.execute(f''' UPDATE raffle
                        SET lockout = -1
                        WHERE discord_id = "{user.mention}";''')
    connection.commit()
    
    em = discord.Embed(title="Lockout Cleared")
    em.add_field(name="Success", value=f"Cleared lockout for {user.display_name}", inline=False)
    await ctx.send(embed=em)

@bot.command()
async def set_lockout(ctx, user: discord.Member, days: int):
    """Set a custom lockout period for a user (Authorized roles only)"""
    if not has_authorized_role(ctx.author):
        await ctx.send("You don't have permission to use this command!")
        return
    
    if days < 0:
        await ctx.send("Days cannot be negative! Use `>clear_lockout` to remove lockout.")
        return
    
    if days == 0:
        lockout_time = -1
        lockout_text = "Lockout cleared"
    else:
        lockout_time = int(time.time() + (days * 24 * 60 * 60))
        lockout_timestamp = datetime.datetime.fromtimestamp(lockout_time)
        lockout_text = f"Locked out until {format_dt(lockout_timestamp, 'f')}"
    
    cursor.execute(f''' UPDATE raffle
                        SET lockout = {lockout_time}
                        WHERE discord_id = "{user.mention}";''')
    connection.commit()
    
    em = discord.Embed(title="Lockout Updated")
    em.add_field(name="Success", value=f"{user.display_name}: {lockout_text}", inline=False)
    await ctx.send(embed=em)

@bot.command()
async def reset_user(ctx, user: discord.Member):
    """Reset a user's tickets and clear lockout (Authorized roles only)"""
    if not has_authorized_role(ctx.author):
        await ctx.send("You don't have permission to use this command!")
        return
    
    cursor.execute(f''' UPDATE raffle
                        SET tickets = 0, lockout = -1
                        WHERE discord_id = "{user.mention}";''')
    connection.commit()
    
    em = discord.Embed(title="User Reset")
    em.add_field(name="Success", value=f"Reset {user.display_name}'s tickets to 0 and cleared lockout", inline=False)
    await ctx.send(embed=em)

@bot.command()
async def view_locked_users(ctx):
    """View all users currently in lockout (Authorized roles only)"""
    if not has_authorized_role(ctx.author):
        await ctx.send("You don't have permission to use this command!")
        return
    
    current_time = int(time.time())
    cursor.row_factory = None
    cursor.execute(f"SELECT discord_id, username, lockout FROM raffle WHERE lockout > {current_time} ORDER BY lockout ASC")
    results = cursor.fetchall()
    cursor.row_factory = lambda cursor, row: row[0]
    
    em = discord.Embed(title="Users in Lockout")
    
    if not results:
        em.add_field(name="Locked Users", value="No users currently locked out", inline=False)
    else:
        locked_text = ""
        for result in results[:10]:  # Limit to first 10 entries
            lockout_time = datetime.datetime.fromtimestamp(result[2])
            locked_text += f"{result[0]} - Until {format_dt(lockout_time, 'R')}\n"
        
        if len(results) > 10:
            locked_text += f"\n... and {len(results) - 10} more users"
        
        em.add_field(name="Locked Users", value=locked_text, inline=False)
        em.add_field(name="Total Locked", value=str(len(results)), inline=True)
    
    await ctx.send(embed=em)

@bot.command()
async def view_all_raffle_entries(ctx):
    """View all raffle database entries"""
    if not has_authorized_role(ctx.author):
        await ctx.send("You don't have permission to use this command!")
        return
    
    cursor.row_factory = None
    cursor.execute("SELECT * FROM raffle ORDER BY tickets DESC")
    results = cursor.fetchall()
    cursor.row_factory = lambda cursor, row: row[0]
    
    em = discord.Embed(title="All Raffle Entries")
    
    if not results:
        em.add_field(name="Database", value="No entries found", inline=False)
    else:
        entry_text = ""
        for result in results[:10]:  # Limit to first 10 entries
            entry_text += f"{result[1]} - {result[3]} tickets\n"
        
        if len(results) > 10:
            entry_text += f"\n... and {len(results) - 10} more entries"
        
        em.add_field(name="Entries (Top 10)", value=entry_text, inline=False)
        em.add_field(name="Total Entries", value=str(len(results)), inline=True)
    
    await ctx.send(embed=em)

@bot.command()
async def raffle(ctx, duration: str, title: str, *, description: str = None):
    """Start a new raffle (Authorized roles only)"""
    if not has_authorized_role(ctx.author):
        await ctx.send("You don't have permission to use this command!")
        return

    # Clean up expired lockouts
    current_time = int(time.time())
    cursor.execute(f''' UPDATE raffle
                        SET lockout = -1
                        WHERE lockout < {current_time} AND lockout > 0''')
    connection.commit()

    def duration_to_seconds(duration_str):
        # Define regex patterns for each time unit
        patterns = {
            'days': r'(\d+)\s*d',
            'hours': r'(\d+)\s*h',
            'minutes': r'(\d+)\s*m',
            'seconds': r'(\d+)\s*s'
        }

        # Initialize total seconds
        total_seconds = 0

        # Extract and convert each time unit
        for unit, pattern in patterns.items():
            match = re.search(pattern, duration_str)
            if match:
                value = int(match.group(1))
                if unit == 'days':
                    total_seconds += value * 86400  # 1 day = 86400 seconds
                elif unit == 'hours':
                    total_seconds += value * 3600   # 1 hour = 3600 seconds
                elif unit == 'minutes':
                    total_seconds += value * 60    # 1 minute = 60 seconds
                elif unit == 'seconds':
                    total_seconds += value         # seconds remain as they are

        return total_seconds

    duration_sec = duration_to_seconds(duration)
    if duration_sec == 0:
        await ctx.send("Invalid duration format! Use format like: 1h30m, 2d, 45m, etc.")
        return
        
    time_end = datetime.timedelta(seconds=duration_sec) + utcnow()  

    embed = discord.Embed(title=title, description=description, timestamp=utcnow())
    embed.add_field(name="Time Left:", value=f"Ends: {format_dt(time_end, style='R')} ({format_dt(time_end, style='f')})", inline=True)
    embed.add_field(name="Entrants:", value="0", inline=True)
    
    view = RaffleView(timeout=None, embed=embed)
    
    # Prepare ping message
    ping_message = ""
    if ping_role_name:
        ping_role = discord.utils.get(ctx.guild.roles, name=ping_role_name)
        if ping_role:
            ping_message = f"{ping_role.mention} "
    
    raffle_message = await ctx.send(content=ping_message, embed=embed, view=view)
    view.original_msg = raffle_message
    
    # Wait for raffle to end
    await asyncio.sleep(duration_sec)
    await view.disable_all_items_text(ctx, time_end)
    
    # Enable reraffle button and update the view
    for item in view.children:
        if item.label == "🔄 Reraffle":
            item.disabled = False
    
    if view.userList:
        winner = random.choice(view.userList)
        view.excluded_winners.append(winner)
        embed.add_field(name="Winner:", value=winner, inline=True)
        await raffle_message.edit(embed=embed, view=view)
        
        # Set 7-day lockout and reset tickets for winner
        seven_days_lockout = int(time.time() + (7 * 24 * 60 * 60))
        cursor.execute(f''' UPDATE raffle
                            SET lockout = {seven_days_lockout}, tickets = 0
                            WHERE discord_id = '{winner}';''')
        connection.commit()
        
        # Get winner's latest message from the raffle channel
        raffle_channel = None
        for channel in ctx.guild.channels:
            if channel.name == raffle_channel_name:
                raffle_channel = channel
                break
        
        winner_message = None
        winner_user_id = int(winner.strip('<@!>'))
        
        if raffle_channel:
            # Look for the winner's latest message in the channel
            twenty_four_hours_ago = datetime.datetime.now(datetime.UTC) - datetime.timedelta(hours=24)
            async for message in raffle_channel.history(after=twenty_four_hours_ago, limit=1000):
                if message.author.id == winner_user_id:
                    winner_message = message
                    break
        
        # Announce winner with their message
        if winner_message:
            await raffle_message.reply(f"🎉 {winner} won the raffle!\n\n{winner_message.content}")
        else:
            await raffle_message.reply(f"🎉 {winner} won the raffle!")
    else:
        await raffle_message.reply("😞 No one joined the raffle")

bot.run(TOKEN, log_handler=None)