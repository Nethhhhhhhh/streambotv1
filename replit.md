# Telegram Music Bot

## Overview
A Telegram music bot built with Python that streams audio/video in group voice chats using Pyrogram and PyTgCalls. It uses yt-dlp to fetch media from YouTube.

## Project Architecture
- **main.py** - Main bot entry point with command handlers and streaming logic
- **config.py** - Configuration file reading from environment variables (gitignored)
- **config.example.py** - Example configuration template
- **image_utils.py** - Creates "Now Playing" images with thumbnails
- **languages.py** - Multi-language support strings
- **generate_session.py** - Helper to generate Pyrogram session strings
- **debug_ytdlp.py** - Debug utility for yt-dlp

## Dependencies
- Python 3.11
- pyrogram - Telegram MTProto API client
- py-tgcalls - Voice chat streaming
- yt-dlp - YouTube media extraction
- Pillow - Image processing
- requests - HTTP requests
- ffmpeg (system dependency)

## Required Secrets
- `API_ID` - Telegram API ID from https://my.telegram.org/
- `API_HASH` - Telegram API Hash
- `BOT_TOKEN` - Telegram Bot Token from @BotFather
- `SESSION_STRING` - Pyrogram session string for user account (generated via generate_session.py)

## Running
Console bot - runs via `python main.py`. No web frontend.
