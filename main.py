import os
import asyncio
import logging
import traceback
from collections import deque
from pyrogram import Client, filters, enums


from pyrogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery
from pyrogram.errors import UserNotParticipant, ChatAdminRequired
import pyrogram.errors

try:
    pyrogram.errors.GroupcallForbidden = pyrogram.errors.GroupCallForbidden
except AttributeError:
    # If GroupCallForbidden doesn't exist either, create a dummy
    pyrogram.errors.GroupcallForbidden = type("GroupcallForbidden", (Exception,), {})

from pytgcalls import PyTgCalls, idle
from pytgcalls.types import MediaStream, AudioQuality, VideoQuality
from pytgcalls.types import StreamEnded
import yt_dlp
import config
from typing import Union
from image_utils import create_now_playing_image
from languages import LANGUAGES

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize Clients
app = Client(
    "music_bot_session_new",
    api_id=config.API_ID,
    api_hash=config.API_HASH,
    bot_token=config.BOT_TOKEN,
)

# ... (user_app and call_py init remain same) ...

# Global Variables
# Queue structure: chat_id -> deque([{"title": str, "link": str, "type": "audio"|"video", "path": str, "user": str}])
QUEUES = {} 
# Admin cache: chat_id -> set(user_ids)
ADMIN_CACHE = {}
# Current track: chat_id -> track_info
CURRENT_TRACK = {}
# User Language Preference: user_id -> lang_code
USER_LANG = {}

def get_lang(user_id):
    return USER_LANG.get(user_id, "kh")

def get_string(user_id, key):
    lang = get_lang(user_id)
    return LANGUAGES.get(lang, LANGUAGES["en"]).get(key, LANGUAGES["en"][key])


user_app = Client(
    "music_user_session",
    api_id=config.API_ID,
    api_hash=config.API_HASH,
    session_string=config.SESSION_STRING,
)

call_py = PyTgCalls(user_app)

# Global Variables
# Queue structure: chat_id -> deque([{"title": str, "link": str, "type": "audio"|"video", "path": str, "user": str}])
QUEUES = {} 
# Admin cache: chat_id -> set(user_ids)
ADMIN_CACHE = {}
# Current track: chat_id -> track_info
CURRENT_TRACK = {}

VIDEO_OPTS = {
    "format": "bestvideo[height<=?720][ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
    "outtmpl": "downloads/%(id)s.%(ext)s",
    "geo_bypass": True,
    "nocheckcertificate": True,
    "http_headers": {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36",
    },
}

AUDIO_OPTS = {
    "format": "bestaudio/best",
    "outtmpl": "downloads/%(id)s.%(ext)s",
    "geo_bypass": True,
    "nocheckcertificate": True,
    "http_headers": {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36",
    },
}

# --- Helper Functions ---

async def is_admin(chat_id: int, user_id: int) -> bool:
    if user_id in config.AUTH_USERS:
        return True

    if chat_id not in ADMIN_CACHE:
        await reload_admin_cache(chat_id)

    return user_id in ADMIN_CACHE.get(chat_id, set())

def seconds_to_min(seconds):
    if seconds is None:
        return "00:00"
    m, s = divmod(seconds, 60)
    h, m = divmod(m, 60)
    if h > 0:
        return "{:02d}:{:02d}:{:02d}".format(h, m, s)
    return "{:02d}:{:02d}".format(m, s)

async def reload_admin_cache(chat_id: int):
    try:
        admins = []
        async for member in app.get_chat_members(chat_id, filter=enums.ChatMembersFilter.ADMINISTRATORS):
            admins.append(member.user.id)
        ADMIN_CACHE[chat_id] = set(admins)
    except Exception as e:
        logger.error(f"Error reloading admins for {chat_id}: {e}")

def get_youtube_stream(link: str, is_video: bool = False):
    opts = VIDEO_OPTS if is_video else AUDIO_OPTS
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(link, download=False)
        return info


async def play_stream(chat_id: int, stream_info: dict, quiet: bool = False):
    try:
        # Update current track
        CURRENT_TRACK[chat_id] = stream_info

        # PyTgCalls MediaStream
        track_path = stream_info["path"]

        # Check if Userbot is in the chat
        try:
            userbot_me = await user_app.get_me()
            try:
                await user_app.get_chat_member(chat_id, userbot_me.id)
            except UserNotParticipant:
                # Userbot not in group, invite it
                logger.info(f"Userbot not in chat {chat_id}, inviting...")
                try:
                    await app.add_chat_members(chat_id, userbot_me.id)
                    logger.info(f"Userbot invited to {chat_id}")
                except Exception as invite_err:
                    logger.error(f"Failed to invite userbot: {invite_err}")
                    await app.send_message(chat_id, f"I cannot invite the Userbot ({userbot_me.mention}) to this chat. Please add it manually or give me 'Add Users' permission.")
                    # We might fail to play if invite failed, but let's try anyway or return
                    # return
        except Exception as e:
            logger.error(f"Error checking/inviting userbot: {e}")

        if stream_info["type"] == "video":
            media_stream = MediaStream(
                track_path,
                audio_parameters=AudioQuality.STUDIO,
                video_parameters=VideoQuality.HD_720p
            )
        else:
            media_stream = MediaStream(
                track_path,
                audio_parameters=AudioQuality.STUDIO
            )

        await call_py.play(chat_id, media_stream)

    except ChatAdminRequired:
        await app.send_message(chat_id, "Bot requires the invite users via link permission to work.")
        await skip_stream(chat_id)
    except Exception as e:
        logger.error(f"Error playing stream: {repr(e)}")
        err_str = str(e)
        if "BOT_METHOD_INVALID" in err_str:
             await app.send_message(chat_id, "I cannot start the Voice Chat. Please start it manually first.")
        elif "Timeout" in err_str or "503" in err_str:
             await app.send_message(chat_id, "Telegram says: Timeout (503). Please ensure the Voice Chat is started and the **User Account** is an Admin.")
        elif "No active call" in err_str:
             await app.send_message(chat_id, "No active call found. Please start the Voice Chat first.")

        # Skip to next if fail
        await skip_stream(chat_id)

async def skip_stream(chat_id: int):
    # Cleanup previous track
    if chat_id in CURRENT_TRACK:
        prev_track = CURRENT_TRACK.pop(chat_id)
        if prev_track and os.path.exists(prev_track.get("path", "")):
            try:
                os.remove(prev_track["path"])
            except Exception as e:
                logger.error(f"Error removing file: {e}")

    if chat_id in QUEUES:
        # Remove current playing
        if len(QUEUES[chat_id]) > 0:
            QUEUES[chat_id].popleft()

        # Check if there is a next song
        if len(QUEUES[chat_id]) > 0:
            next_track = QUEUES[chat_id][0]
            await play_stream(chat_id, next_track)
        else:
            try:
                await call_py.leave_call(chat_id)
            except Exception as e:
                if "not in a call" in str(e):
                    pass
                else:
                    logger.error(f"Error leaving call: {e}")
    else:
        try:
            await call_py.leave_call(chat_id)
        except Exception as e:
            logger.error(f"Error leaving call: {e}")

# --- Commands ---

@app.on_message(filters.command("start"))
async def start_command(client, message):
    user_id = message.from_user.id
    if user_id not in USER_LANG:
        # Show language selection
        buttons = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("ភាសាខ្មែរ 🇰🇭", callback_data="set_lang_kh"),
                InlineKeyboardButton("English 🇺🇸", callback_data="set_lang_en")
            ],
            [
                InlineKeyboardButton("Indonesia 🇮🇩", callback_data="set_lang_id"),
                InlineKeyboardButton("India 🇮🇳", callback_data="set_lang_hi")
            ]
        ])
        await message.reply_text(
            get_string(user_id, "select_lang"),
            reply_markup=buttons
        )
    else:
        # Show main menu
        caption = get_string(user_id, "start_caption")
        buttons = InlineKeyboardMarkup([
            [
                InlineKeyboardButton(get_string(user_id, "commands_btn"), callback_data="help_commands"),
                InlineKeyboardButton(get_string(user_id, "support_btn"), url="https://t.me/telegram")
            ],
            [
                 InlineKeyboardButton("Change Language 🌐", callback_data="change_lang")
            ]
        ])
        await message.reply_text(caption, reply_markup=buttons)

@app.on_callback_query(filters.regex("^set_lang_"))
async def set_lang_handler(client, query: CallbackQuery):
    lang_code = query.data.split("_")[2]
    user_id = query.from_user.id
    USER_LANG[user_id] = lang_code

    await query.answer(get_string(user_id, "lang_set"))

    # Show main menu after setting language
    caption = get_string(user_id, "start_caption")
    buttons = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(get_string(user_id, "commands_btn"), callback_data="help_commands"),
            InlineKeyboardButton(get_string(user_id, "support_btn"), url="https://t.me/telegram")
        ],
        [
                InlineKeyboardButton("Change Language 🌐", callback_data="change_lang")
        ]
    ])
    await query.message.edit_text(caption, reply_markup=buttons)

@app.on_callback_query(filters.regex("^change_lang$"))
async def change_lang_handler(client, query: CallbackQuery):
    user_id = query.from_user.id
    buttons = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("ភាសាខ្មែរ 🇰🇭", callback_data="set_lang_kh"),
            InlineKeyboardButton("English 🇺🇸", callback_data="set_lang_en")
        ],
        [
            InlineKeyboardButton("Indonesia 🇮🇩", callback_data="set_lang_id"),
            InlineKeyboardButton("India 🇮🇳", callback_data="set_lang_hi")
        ]
    ])
    await query.message.edit_text(
        get_string(user_id, "select_lang"),
        reply_markup=buttons
    )

@app.on_callback_query(filters.regex("^help_commands$"))
async def help_commands_handler(client, query: CallbackQuery):
    user_id = query.from_user.id
    caption = get_string(user_id, "commands_caption")

    buttons = InlineKeyboardMarkup([
        [InlineKeyboardButton("Back", callback_data="start_menu")]
    ])
    await query.message.edit_text(caption, reply_markup=buttons)

@app.on_callback_query(filters.regex("^start_menu$"))
async def start_menu_handler(client, query: CallbackQuery):
    user_id = query.from_user.id
    caption = get_string(user_id, "start_caption")
    buttons = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(get_string(user_id, "commands_btn"), callback_data="help_commands"),
            InlineKeyboardButton(get_string(user_id, "support_btn"), url="https://t.me/telegram")
        ],
        [
                InlineKeyboardButton("Change Language 🌐", callback_data="change_lang")
        ]
    ])
    await query.message.edit_text(caption, reply_markup=buttons)

@app.on_message(filters.command(["play", "vplay"]))
async def play_handler(client, message):
    chat_id = message.chat.id
    text = message.text.split(None, 1)

    # Check args
    query = ""
    force_play = False
    video_mode = False

    if message.command[0] == "vplay":
        video_mode = True

    if len(text) > 1:
        args = text[1].split()
        clean_args = []
        for arg in args:
            if arg == "-f":
                force_play = True
            elif arg == "-v":
                video_mode = True
            else:
                clean_args.append(arg)
        query = " ".join(clean_args)

    # Handle Reply
    if message.reply_to_message:
        if message.reply_to_message.audio or message.reply_to_message.voice:
             # Download and play logic for files would go here
             # For this example, we focus on the URL/Youtube requirement first as it's more complex
             await message.reply_text(get_string(message.from_user.id, "reply_file_not_supported"))
             return
    elif not query:
        await message.reply_text(get_string(message.from_user.id, "provide_query"))
        return

    m = await message.reply_text(get_string(message.from_user.id, "executing"))

    # YT-DLP Search/Extract
    try:
        # ... (same) ...
        opts = VIDEO_OPTS if video_mode else AUDIO_OPTS

        def run_ytdlp():
            with yt_dlp.YoutubeDL(opts) as ydl:
                if "http" in query:
                    info = ydl.extract_info(query, download=True)
                    return info
                else:
                    info = ydl.extract_info(f"ytsearch:{query}", download=True)["entries"][0]
                    return info

        info = await asyncio.to_thread(run_ytdlp)

        title = info["title"]
        # Use the requested filename
        filename = ydl.prepare_filename(info) if 'ydl' in locals() else info.get('requested_downloads', [{}])[0].get('filepath') or info.get('_filename')

        # If prepare_filename cannot be used (ydl context closed), we can re-instantiate or try to guess.
        # Better way: yt-dlp info dict has 'requested_downloads' -> 'filepath' if download=True
        if not filename:
             filename = info.get("requested_downloads", [{}])[0].get("filepath")

        # Get thumbnail and duration
        thumbnail = info.get("thumbnail")
        duration = info.get("duration")
        duration_str = seconds_to_min(duration)

        track_info = {
            "title": title,
            "path": filename, 
            "type": "video" if video_mode else "audio",
            "user": message.from_user.mention,
            "link": info.get("webpage_url", query),
            "thumbnail": thumbnail,
            "duration": duration_str
        }

        # Generate Custom Image
        if thumbnail:
            img_path = f"downloads/now_playing_{chat_id}.jpg"
            duration_text = get_string(message.from_user.id, "image_duration").format(duration_str)
            user_text = get_string(message.from_user.id, "image_requested_by").format(message.from_user.first_name)

            track_info["generated_image"] = await asyncio.to_thread(
                create_now_playing_image, 
                thumbnail, 
                title, 
                duration_text, 
                user_text, 
                img_path
            )
        else:
             track_info["generated_image"] = None
    except Exception as e:
        traceback.print_exc()
        await m.edit_text(get_string(message.from_user.id, "error_fetching").format(e))
        return

    # Queue Logic
    if chat_id not in QUEUES:
        QUEUES[chat_id] = deque()

    # Buttons
    buttons = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("▷", callback_data="resume"),
            InlineKeyboardButton("II", callback_data="pause"), 
            InlineKeyboardButton("⏭", callback_data="skip"),
            InlineKeyboardButton("▢", callback_data="stop")
        ]
    ])

    if force_play:
        QUEUES[chat_id].clear()
        QUEUES[chat_id].append(track_info)
        await play_stream(chat_id, track_info, quiet=True)
        caption = get_string(message.from_user.id, "play_caption").format(
            title, duration_str, track_info['user']
        )
        await m.delete()

        img = track_info.get("generated_image") or thumbnail
        if img:
             await message.reply_photo(photo=img, caption=caption, reply_markup=buttons)
        else:
             await message.reply_text(caption, reply_markup=buttons)
    else:
        QUEUES[chat_id].append(track_info)
        if len(QUEUES[chat_id]) == 1:
            await play_stream(chat_id, track_info, quiet=True)
            caption = get_string(message.from_user.id, "play_caption").format(
                title, duration_str, track_info['user']
            )
            await m.delete()

            img = track_info.get("generated_image") or thumbnail
            if img:
                 await message.reply_photo(photo=img, caption=caption, reply_markup=buttons)
            else:
                 await message.reply_text(caption, reply_markup=buttons)
        else:
            caption = get_string(message.from_user.id, "queue_caption").format(
                title, len(QUEUES[chat_id]), track_info['user']
            )
            await m.delete()
            # For queue, maybe keep original thumbnail or generate a simple one? 
            # Let's use the generated one for consistency if available, or just thumbnail
            img = track_info.get("generated_image") or thumbnail
            if img:
                 await message.reply_photo(photo=img, caption=caption)
            else:
                 await message.reply_text(caption)

@app.on_message(filters.command(["pause", "resume", "skip", "stop"]))
async def control_handler(client, message):
    chat_id = message.chat.id
    user_id = message.from_user.id

    if not await is_admin(chat_id, user_id):
        await message.reply_text(get_string(user_id, "not_authorized"))
        return

    cmd = message.command[0]

    try:
        if cmd == "pause":
            await call_py.pause(chat_id)
            await message.reply_text(get_string(user_id, "paused"))
        elif cmd == "resume":
            await call_py.resume(chat_id)
            await message.reply_text(get_string(user_id, "resumed"))
        elif cmd == "skip":
            await skip_stream(chat_id)
            await message.reply_text(get_string(user_id, "skipped"))
        elif cmd == "stop":
            QUEUES[chat_id].clear()
            await call_py.leave_call(chat_id)
            await message.reply_text(get_string(user_id, "stopped"))
    except Exception as e:
        await message.reply_text(f"Error: {e}")

@app.on_message(filters.command("seek"))
async def seek_handler(client, message):
     # PyTgCalls seek sends a timestamp in seconds to seek to
     # Note: Seeking might not work perfectly with all direct URL streams depending on server support
    chat_id = message.chat.id
    user_id = message.from_user.id

    if not await is_admin(chat_id, user_id):
        await message.reply_text(get_string(user_id, "not_authorized"))
        return

    if len(message.command) < 2:
        await message.reply_text("Usage: /seek [seconds]")
        return

    try:
        seconds = int(message.command[1])
        # We need to calculate new position conceptually or just tell backend
        # pytgcalls `seek` method takes time in seconds? 
        # Actually PyTgCalls `seek` implementation details depend on the wrapper. 
        # The standard `seek` method takes timestamp.
        # But for direct URL streams it might just restart connection with offset if wrapped correctly.
        # Assuming PyTgCalls library support:
        await call_py.seek(chat_id, seconds) 
        await message.reply_text(f"Seeked to {seconds} seconds.")
    except ValueError:
        await message.reply_text("Invalid duration.")
    except Exception as e:
        await message.reply_text(f"Seek failed: {e}")

@app.on_message(filters.command("seekback"))
async def seekback_handler(client, message):
    # This is more complex as we need current position.
    await message.reply_text("Seekback not fully supported in this version.")

@app.on_message(filters.command("queue"))
async def queue_handler(client, message):
    chat_id = message.chat.id
    user_id = message.from_user.id
    if chat_id not in QUEUES or not QUEUES[chat_id]:
        await message.reply_text(get_string(user_id, "queue_empty"))
        return

    text = "**Queue:**\n"
    for i, track in enumerate(QUEUES[chat_id]):
        text += f"{i+1}. {track['title']} requested by {track['user']}\n"

    await message.reply_text(text)

@app.on_message(filters.command("auth"))
async def auth_handler(client, message):
    # Only admins can use this
    # Simplification: Only the bot owner or real admins can use
    if not await is_admin(message.chat.id, message.from_user.id):
        return

    if not message.reply_to_message:
        await message.reply_text("Reply to a user to authorize them.")
        return

    user_id = message.reply_to_message.from_user.id
    config.AUTH_USERS.add(user_id)
    await message.reply_text(get_string(message.from_user.id, "auth_success").format(message.reply_to_message.from_user.mention))

@app.on_message(filters.command("unauth"))
async def unauth_handler(client, message):
    if not await is_admin(message.chat.id, message.from_user.id):
        return

    if not message.reply_to_message:
        await message.reply_text("Reply to a user to unauthorize them.")
        return

    user_id = message.reply_to_message.from_user.id
    if user_id in config.AUTH_USERS:
        config.AUTH_USERS.remove(user_id)
        await message.reply_text(get_string(message.from_user.id, "unauth_success").format(message.reply_to_message.from_user.mention))
    else:
        await message.reply_text(get_string(message.from_user.id, "user_not_auth"))

@app.on_message(filters.command("reload"))
async def reload_handler(client, message):
    await reload_admin_cache(message.chat.id)
    await message.reply_text(get_string(message.from_user.id, "admin_cache_reloaded"))

@app.on_callback_query(filters.regex("^(pause|resume|skip|stop)$"))
async def callback_handler(client, query: CallbackQuery):
    chat_id = query.message.chat.id
    user_id = query.from_user.id
    data = query.data

    if not await is_admin(chat_id, user_id):
        await query.answer(get_string(user_id, "not_authorized"), show_alert=True)
        return

    try:
        if data == "pause":
            await call_py.pause(chat_id)
            await query.answer(get_string(user_id, "paused"))
        elif data == "resume":
            await call_py.resume(chat_id)
            await query.answer(get_string(user_id, "resumed"))
        elif data == "skip":
            await skip_stream(chat_id)
            await query.answer(get_string(user_id, "skipped"))
        elif data == "stop":
            # Clear queue and leave
            if chat_id in QUEUES:
                QUEUES[chat_id].clear()
            await call_py.leave_call(chat_id)
            await query.answer(get_string(user_id, "stopped"))
    except Exception as e:
        await query.answer(f"Error: {e}", show_alert=True)

# --- PyTgCalls Handlers ---

@call_py.on_update()
async def on_stream_end(client, update):
    if isinstance(update, StreamEnded):
        try:
            chat_id = update.chat_id
            await skip_stream(chat_id)
        except AttributeError:
            logger.error(f"StreamEnded update has no chat_id: {update}")
        except Exception as e:
            logger.error(f"Error in stream end handler: {e}")

# --- Start ---

async def main():
    if not os.path.exists("downloads"):
        os.makedirs("downloads")

    print("Starting Bot...")

    # Start both clients
    await app.start()
    try:
        await call_py.start()
    except Exception as e:
        if "unpack requires a buffer of" in str(e):
             logger.error("\n\n" + "="*50)
             logger.error("CRITICAL ERROR: INVALID SESSION STRING")
             logger.error("="*50)
             logger.error("The SESSION_STRING in your .env file is invalid or a placeholder.")
             logger.error("Please run 'python generate_session.py' to generate a valid session string.")
             logger.error("Then paste it into your .env file.")
             logger.error("="*50 + "\n")
             return
        raise e

    # CRITICAL FIX: Populate peer cache for userbot
    try:
        print("Refreshing peer cache...")
        async for dialog in user_app.get_dialogs(limit=20):
             pass
        print("Peer cache refreshed.")
    except Exception as e:
        logger.error(f"Error refreshing peer cache: {e}")

    await idle()

if __name__ == "__main__":
    loop = asyncio.get_event_loop()
    loop.run_until_complete(main())

