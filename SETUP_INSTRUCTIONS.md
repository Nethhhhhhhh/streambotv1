# Setup Instructions for Telegram Music Bot

## 1. Get Your Telegram API Credentials
1. Go to [https://my.telegram.org](https://my.telegram.org) and log in.
2. Click on **API Development Tools**.
3. Create a new application (give it any name).
4. Copy your **App api_id** and **App api_hash**.

## 2. Get Your Bot Token
1. Open Telegram and search for **@BotFather**.
2. Start a chat and send `/newbot`.
3. Follow the instructions to create a bot.
4. Copy the **HTTP API Token**.

## 3. Update Configuration
1. Open the file `h:\streamfix\streambot\.env` in your editor.
2. detailed instructions:
   - Replace `123456` with your **App api_id**.
   - Replace `your_api_hash_here` with your **App api_hash**.
   - Replace `your_bot_token_here` with your **Bot Token**.

## 4. Generate Session String (USERBOT)
This bot uses a "Userbot" (your personal account) to play music in calls.
1. Open a terminal in `h:\streamfix\streambot`.
2. Run this command:
   ```bash
   python generate_session.py
   ```
3. Enter your phone number when prompted (e.g., `+1234567890`).
4. Enter the code you receive from Telegram.
5. Setup your 2FA password if you have one.
6. **Copy the long Session String** it prints.
7. Paste it into `.env` replacing `your_session_string_here`.

## 5. Run the Bot
1. Run `python main.py` again.
