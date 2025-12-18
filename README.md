# Raffle Bot

A Discord bot for running raffles with message activ### **Command Examples:**

```
>raffle 2h "Weekly Giveaway" "Win awesome prizes!"
>set_raffle_channel general
>set_authorized_roles Admin, Moderator, Staff
>clear_authorized_roles
>set_ping_role Raffle Notifications
>view_ping_role
>view_authorized_roles
>edit_raffle_tickets @username 3
>view_raffle_db @username
>set_lockout @username 3
>view_locked_users
>reset_user @username
```

### **Winner Announcement Format:**

When someone wins, the bot announces like this:
```
🎉 @Winner won the raffle!

[Their latest message content]
```ements.


## Setup

1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

2. Edit `config.py` with your bot token and default raffle channel:
   ```python
   TOKEN='your_bot_token_here'
   RAFFLE_CHANNEL="general"  # Default channel name
   ```

3. Run the bot:
   ```bash
   python bot.py
   ```

## Commands

### Text Commands (using `>` prefix)

- `>raffle <duration> <title> [description]` - Start a new raffle (Authorized roles only)
  - Duration format: `1h30m`, `2d`, `45m`, `1h`, etc.
  - Example: `>raffle 1h30m "Epic Giveaway" "Win cool stuff!"`

- `>set_raffle_channel <channel_name>` - Set the channel for activity requirement (Authorized roles only)
  - Example: `>set_raffle_channel general`

- `>set_authorized_roles <roles>` - Set which roles can use bot commands (Admin only)
  - Example: `>set_authorized_roles @Admin, @Moderator, Staff` or `>set_authorized_roles Admin, Moderator, Staff`

- `>clear_authorized_roles` - Clear all authorized roles, admin-only mode (Admin only)

- `>view_authorized_roles` - View which roles can use bot commands (Authorized roles only)

- `>set_ping_role <role_name>` - Set role to ping when raffles start (Authorized roles only)
  - Example: `>set_ping_role @Raffle Notifications` or `>set_ping_role Raffle Notifications`
  - Use `>set_ping_role none` to disable

- `>view_ping_role` - View current ping role setting (Authorized roles only)

- `>view_raffle_db [user]` - View raffle database entries (Authorized roles only)
  - Example: `>view_raffle_db @username`

- `>edit_raffle_tickets <user> <tickets>` - Edit a user's ticket count (Authorized roles only)
  - Example: `>edit_raffle_tickets @username 5`

- `>view_all_raffle_entries` - View all raffle database entries (Authorized roles only)

- `>clear_lockout <user>` - Clear a user's raffle lockout (Authorized roles only)
  - Example: `>clear_lockout @username`

- `>set_lockout <user> <days>` - Set custom lockout period in days (Authorized roles only)
  - Example: `>set_lockout @username 3` (3 days), `>set_lockout @username 0` (clear lockout)

- `>reset_user <user>` - Reset user's tickets to 0 and clear lockout (Authorized roles only)
  - Example: `>reset_user @username`

- `>view_locked_users` - View all users currently in lockout (Authorized roles only)

- `>ping` - Test if bot is responsive (Authorized roles only)

### Command Examples:

```
>raffle 2h "Weekly Giveaway" "Win awesome prizes!"
>set_raffle_channel general
>set_authorized_roles Admin, Moderator, Staff
>view_authorized_roles
>edit_raffle_tickets @username 3
>view_raffle_db @username
```

## Permissions

The bot uses a role-based permission system:

- **Administrator permissions**: Always have full access to all commands
- **No authorized roles by default**: Initially, only administrators can use bot commands
- **Configurable authorized roles**: Admins can add roles that can use bot commands
- **Regular users**: Can only participate in raffles by clicking the entry button

To allow other roles to use bot commands: `>set_authorized_roles Admin, Moderator, Staff`
To return to admin-only mode: `>clear_authorized_roles`

## How It Works

1. **Entry Requirement**: Users must have sent at least one message in the designated channel within the last 24 hours
2. **Ticket System**: Each user starts with 1 ticket when entering, but admins can modify ticket counts
3. **Weighted Selection**: More tickets = higher chance of winning
4. **Winner Lockout**: Winners are automatically locked out from entering new raffles for 7 days
5. **Ticket Reset**: Winner's tickets are reset to 0 when they win
6. **Reraffle Feature**: After a raffle ends, the "🔄 Reraffle" button becomes available to select a new winner from remaining eligible users
7. **Database Storage**: All user data is stored in SQLite database (`userData.db`)

## Lockout System

- **7-Day Cooldown**: Winners cannot enter new raffles for 7 days after winning
- **Automatic Cleanup**: Expired lockouts are automatically cleared when new raffles start
- **Manual Override**: Authorized users can clear lockouts with `>clear_lockout @user`
- **Custom Lockouts**: Set custom lockout periods with `>set_lockout @user <days>`
- **Ticket Reset**: Winners' tickets are reset to 0 and must be manually restored by admins if desired
- **User Management**: `>reset_user @user` clears both tickets and lockout
- **View Locked Users**: `>view_locked_users` shows all currently locked out users

## Database Schema

The bot uses SQLite with the following table:

```sql
CREATE TABLE raffle (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    discord_id TEXT UNIQUE,
    username TEXT,
    tickets INTEGER,
    lockout INTEGER DEFAULT -1
);
```

Note: `lockout` field stores Unix timestamp for when the lockout expires, or -1 if no lockout.

## Notes

- The bot uses a role-based permission system with customizable authorized roles
- **Default mode**: Only administrators can use bot commands initially
- Administrators can add authorized roles as needed with `>set_authorized_roles`
- Ping role feature allows notifying a specific role when raffles start
- Activity is checked by scanning the last 1000 messages in the designated channel (covers roughly 24 hours of activity in most channels)
- Winners are excluded from reraffles to ensure fairness
- When announcing winners, the bot includes their latest message from the required channel
- All raffle data persists between bot restarts
