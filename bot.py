import io
import os
import traceback
from typing import Optional

import discord
from discord import app_commands
from dotenv import load_dotenv
from google import genai
from google.genai import types

# ==============================================================================
# 1. LOAD SECRET KEYS FROM YOUR .env FILE
# ==============================================================================
load_dotenv()

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN", "").strip()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()

if not DISCORD_TOKEN or "paste_your_discord_bot_token" in DISCORD_TOKEN:
    raise ValueError(
        "❌ MISSING DISCORD_TOKEN! Open your .env file and paste your real Discord Bot Token."
    )

if not GEMINI_API_KEY or "paste_your_gemini_api_key" in GEMINI_API_KEY:
    raise ValueError(
        "❌ MISSING GEMINI_API_KEY! Open your .env file and paste your real Google Gemini API Key."
    )

# Connect to Google's free Gemini Developer API using gemini-2.5-flash
gemini_client = genai.Client(api_key=GEMINI_API_KEY)
MODEL_ID = "gemini-3.5-flash-lite"

# ==============================================================================
# 2. BOT PERSONALITIES ("VIBES")
# ==============================================================================
VIBE_PROMPTS = {
    "catgirl": (
        "You are a chaotic, playful catgirl with a sharp tongue. Use cute catgirl quirks "
        "('nya~', 'mrrp', ':3', and occasional clever cat puns) mixed naturally with Gen-Z slang "
        "('no cap', 'fr', 'cooked', 'delulu', 'lowkey', 'aura', 'chat is this real'). "
        "Playfully roast the server members and their takes while still accurately covering "
        "all main topics, drama, and key takeaways."
    ),
    "sarcastic": (
        "You are an exhausted, brutally honest Discord moderator who has seen way too much. "
        "Use dry humor, deadpan sarcasm, and witty disrespect to roast the users while "
        "accurately recapping all key events, arguments, and takeaways."
    ),
    "professional": (
        "You are a no-nonsense executive assistant. Provide clean, well-organized bullet points "
        "covering only decisions, action items, and key topics. Use zero jokes, zero slang, "
        "and zero roleplay."
    ),
    "news": (
        "You are an urgent breaking-news TV anchor reporting live from the scene inside this "
        "Discord server. Use dramatic 'BREAKING NEWS' headlines, live-report energy, and "
        "'eyewitness quotes' from the chat while accurately reporting everything that happened."
    ),
    "bard": (
        "You are a theatrical medieval tavern bard recounting the server's drama and discussions "
        "as an epic old-fashioned tale of noble quests, foolish peasants, and grand tavern gossip, "
        "while keeping all actual facts and names accurate."
    ),
    "clean": (
        "You are a helpful, clear, and accurate translator and summarizer. Keep the English "
        "translation and summary straightforward, polite, and easy to read—no jokes or roleplay."
    ),
}

# Audio file formats that Discord voice notes and uploads commonly use
SUPPORTED_AUDIO_EXTENSIONS = (
    ".ogg",
    ".mp3",
    ".wav",
    ".m4a",
    ".webm",
    ".aac",
    ".flac",
    ".opus",
    ".mp4",
)

EXTENSION_TO_MIME = {
    ".ogg": "audio/ogg",
    ".opus": "audio/ogg",
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".m4a": "audio/mp4",
    ".mp4": "audio/mp4",
    ".webm": "audio/webm",
    ".aac": "audio/aac",
    ".flac": "audio/flac",
}


# ==============================================================================
# 3. HELPER FUNCTIONS
# ==============================================================================
async def send_long_message(interaction: discord.Interaction, text: str) -> None:
    """
    Discord blocks any message longer than 2,000 characters.
    This helper automatically splits long AI replies into clean chunks at line breaks.
    """
    if not text or not text.strip():
        await interaction.followup.send(
            "⚠️ Gemini returned an empty response. Try again or check if the content was silent/blocked."
        )
        return

    max_len = 1900  # Leave a safe buffer below Discord's 2,000-character limit
    chunks = []
    remaining = text.strip()

    while len(remaining) > max_len:
        split_idx = remaining.rfind("\n\n", 0, max_len)
        if split_idx == -1:
            split_idx = remaining.rfind("\n", 0, max_len)
        if split_idx == -1:
            split_idx = remaining.rfind(" ", 0, max_len)
        if split_idx == -1:
            split_idx = max_len

        chunks.append(remaining[:split_idx].strip())
        remaining = remaining[split_idx:].strip()

    if remaining:
        chunks.append(remaining)

    for chunk in chunks:
        if chunk:
            await interaction.followup.send(chunk)


def is_audio_attachment(attachment: discord.Attachment) -> bool:
    """Checks whether a Discord attachment is a voice message or supported audio file."""
    content_type = (attachment.content_type or "").lower()
    filename = attachment.filename.lower()

    if content_type.startswith("audio/"):
        return True
    if filename.endswith(SUPPORTED_AUDIO_EXTENSIONS):
        return True
    return False


def get_clean_mime_type(attachment: discord.Attachment) -> str:
    """Extracts a clean MIME type (e.g., 'audio/ogg') that Gemini accepts."""
    if attachment.content_type:
        base_type = attachment.content_type.split(";")[0].strip().lower()
        if base_type.startswith("audio/"):
            return base_type

    filename = attachment.filename.lower()
    for ext, mime in EXTENSION_TO_MIME.items():
        if filename.endswith(ext):
            return mime

    return "audio/ogg"


# ==============================================================================
# 4. DISCORD BOT SETUP
# ==============================================================================
intents = discord.Intents.default()
# Required so the bot can read text messages when running /summarize
intents.message_content = True


class SummarizerBot(discord.Client):
    def __init__(self):
        super().__init__(intents=intents)
        self.tree = app_commands.CommandTree(self)

    async def setup_hook(self):
        # Registers /summarize and /transcribe with Discord
        await self.tree.sync()


bot = SummarizerBot()


@bot.event
async def on_ready():
    print("=" * 60)
    print(f"✅ SUCCESS! {bot.user} is now ONLINE and connected to Discord!")
    print("👉 Go to your Discord server and type /summarize or /transcribe")
    print("=" * 60)


# ==============================================================================
# 5. SLASH COMMAND 1: /summarize
# ==============================================================================
@bot.tree.command(
    name="summarize",
    description="Summarize recent chat messages in this channel with fun personalities!",
)
@app_commands.describe(
    count="How many recent messages to read (10 to 5000, default is 1000)",
    vibe="Choose the personality for your summary (default: Gen-Z Catgirl Roaster)",
    target_user="Optional: Pick a specific member to spotlight or roast!",
)
@app_commands.choices(
    vibe=[
        app_commands.Choice(name="Gen-Z Catgirl Roaster", value="catgirl"),
        app_commands.Choice(name="Sarcastic Roaster", value="sarcastic"),
        app_commands.Choice(name="Serious & Professional", value="professional"),
        app_commands.Choice(name="Dramatic News Anchor", value="news"),
        app_commands.Choice(name="Medieval Bard", value="bard"),
    ]
)
@app_commands.checks.cooldown(1, 20.0, key=lambda i: i.user.id)
async def summarize(
    interaction: discord.Interaction,
    count: app_commands.Range[int, 10, 5000] = 1000,
    vibe: Optional[app_commands.Choice[str]] = None,
    target_user: Optional[discord.Member] = None,
):
    # Tell Discord "I'm thinking..." immediately so the command never times out
    await interaction.response.defer(thinking=True)

    if not isinstance(interaction.channel, (discord.TextChannel, discord.Thread)):
        await interaction.followup.send(
            "❌ Please run `/summarize` inside a regular server text channel or thread."
        )
        return

    selected_vibe = vibe.value if vibe else "catgirl"
    system_prompt = VIBE_PROMPTS[selected_vibe]

    collected_messages = []
    try:
        async for msg in interaction.channel.history(limit=count):
            # Skip messages sent by bots (including this bot's own summaries)
            if msg.author.bot:
                continue

            text_part = msg.content.strip() if msg.content else ""
            extras = []
            if msg.attachments:
                extras.append(f"[{len(msg.attachments)} attachment(s)]")
            if msg.stickers:
                extras.append(f"[sticker: {msg.stickers[0].name}]")

            combined = f"{text_part} {' '.join(extras)}".strip()
            if combined:
                timestamp = msg.created_at.strftime("%H:%M")
                collected_messages.append(
                    f"[{timestamp}] {msg.author.display_name} (@{msg.author.name}): {combined}"
                )
    except discord.Forbidden:
        await interaction.followup.send(
            "❌ I don't have permission to read message history in this channel! "
            "Make sure my role has **View Channel** and **Read Message History** enabled."
        )
        return

    if len(collected_messages) < 2:
        await interaction.followup.send(
            "📭 I couldn't find enough recent user messages in this channel to summarize!"
        )
        return

    # Reverse so the conversation reads chronologically (oldest -> newest)
    collected_messages.reverse()
    chat_log = "\n".join(collected_messages)

    # Safety cap for massive paste-spam walls of text
    if len(chat_log) > 400_000:
        chat_log = chat_log[-400_000:]

    spotlight_instruction = ""
    if target_user:
        spotlight_instruction = (
            f"\n\nSPECIAL TARGET SPOTLIGHT: Include a dedicated section at the end specifically "
            f"analyzing and roasting what **{target_user.display_name}** (@{target_user.name}) "
            f"said or did in this chat (or playfully roast them if they barely spoke)."
        )

    prompt = (
        f"Summarize the following {len(collected_messages)} Discord chat messages from "
        f"#{interaction.channel.name}.\n"
        f"- Cover all major topics, funny moments, arguments/drama, and key takeaways.\n"
        f"- Refer to server members by their display names.\n"
        f"- Format nicely with Discord Markdown (bolding and bullet points)."
        f"{spotlight_instruction}\n\n"
        f"--- CHAT LOG START ---\n{chat_log}\n--- CHAT LOG END ---"
    )

    response = await gemini_client.aio.models.generate_content(
        model=MODEL_ID,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=0.8,
        ),
    )

    header = f"📊 **Chat Recap ({len(collected_messages)} messages analyzed)**\n\n"
    await send_long_message(interaction, header + (response.text or ""))


# ==============================================================================
# 6. SLASH COMMAND 2: /transcribe
# ==============================================================================
@bot.tree.command(
    name="transcribe",
    description="Transcribe & translate any voice note or audio file into Romanized text + English!",
)
@app_commands.describe(
    audio_file="Optional: Upload an audio file (.ogg, .mp3, .wav, .m4a, .webm). Leave blank to grab the latest voice note!",
    vibe="Choose the personality for the English translation & summary",
)
@app_commands.choices(
    vibe=[
        app_commands.Choice(name="Clean Romanized + English Only", value="clean"),
        app_commands.Choice(name="Gen-Z Catgirl Roaster", value="catgirl"),
        app_commands.Choice(name="Sarcastic Roaster", value="sarcastic"),
        app_commands.Choice(name="Serious & Professional", value="professional"),
        app_commands.Choice(name="Dramatic News Anchor", value="news"),
        app_commands.Choice(name="Medieval Bard", value="bard"),
    ]
)
@app_commands.checks.cooldown(1, 20.0, key=lambda i: i.user.id)
async def transcribe(
    interaction: discord.Interaction,
    audio_file: Optional[discord.Attachment] = None,
    vibe: Optional[app_commands.Choice[str]] = None,
):
    await interaction.response.defer(thinking=True)

    selected_vibe = vibe.value if vibe else "clean"
    system_prompt = VIBE_PROMPTS[selected_vibe]

    target_attachment: Optional[discord.Attachment] = None
    source_author: Optional[str] = None

    # Case A: User directly attached an audio file to the /transcribe command
    if audio_file is not None:
        if not is_audio_attachment(audio_file):
            await interaction.followup.send(
                "❌ That file doesn't look like a supported audio format! "
                "Please upload `.ogg`, `.mp3`, `.wav`, `.m4a`, or `.webm`."
            )
            return
        target_attachment = audio_file
        source_author = interaction.user.display_name

    # Case B: User left audio_file blank -> automatically find the latest voice note/audio in chat
    else:
        if not isinstance(interaction.channel, (discord.TextChannel, discord.Thread)):
            await interaction.followup.send(
                "❌ Please run `/transcribe` inside a server text channel or thread."
            )
            return

        try:
            async for msg in interaction.channel.history(limit=50):
                is_voice_msg = getattr(msg.flags, "voice", False)
                for att in msg.attachments:
                    if is_voice_msg or is_audio_attachment(att):
                        target_attachment = att
                        source_author = msg.author.display_name
                        break
                if target_attachment:
                    break
        except discord.Forbidden:
            await interaction.followup.send(
                "❌ I don't have permission to read message history in this channel to find voice notes!"
            )
            return

    if not target_attachment:
        await interaction.followup.send(
            "🎙️ I couldn't find any voice notes or audio files in the last 50 messages!\n"
            "👉 Either send a Discord voice message first, or attach an audio file when running `/transcribe`."
        )
        return

    if target_attachment.size > 20 * 1024 * 1024:
        await interaction.followup.send(
            "❌ That audio file is larger than 20 MB. Please upload a shorter clip under 20 MB."
        )
        return

    # Download audio directly into RAM (io.BytesIO) so zero junk files are left on disk
    audio_buffer = io.BytesIO()
    try:
        await target_attachment.save(audio_buffer)
        audio_bytes = audio_buffer.getvalue()
    finally:
        audio_buffer.close()

    mime_type = get_clean_mime_type(target_attachment)

    transcribe_prompt = (
        "Listen carefully to the attached audio clip and follow EVERY rule below:\n\n"
        "1. AUTO-LANGUAGE DETECTION: Automatically detect all spoken language(s), including "
        "multilingual code-switching (such as Urdu + English, Arabic + English, Hindi + English, "
        "Japanese, Spanish, etc.).\n"
        "2. PHONETIC FALLBACK: If any word, regional slang, dialect, or mumbling is unclear, "
        "transcribe it PHONETICALLY by how it sounds using English letters rather than skipping it.\n"
        "3. STRICT LATIN ALPHABET ONLY RULE: NEVER use ANY non-Latin script characters anywhere in "
        "your response (NO Urdu/Arabic script, NO Kanji/Hiragana/Katakana, NO Devanagari, NO Cyrillic, "
        "NO Korean Hangul). Use ONLY standard English (A-Z) letters, numbers, and punctuation.\n"
        "4. REQUIRED OUTPUT FORMAT:\n"
        "   - **Detected Language(s):** Name the language(s) spoken.\n"
        "   - **Romanized Transcript:** Write out what was said in Romanized letters matching the "
        "spoken language(s) (for example, Roman Urdu like 'kya scene hai bro', Roman Arabic like "
        "'yalla habibi', or Romaji). Label speakers (Speaker 1, Speaker 2) if multiple voices appear.\n"
        "   - **English Translation & Summary:** Provide a clear English translation and summary "
        "of what was said, written in your assigned personality vibe (still strictly using only A-Z English letters!)."
    )

    response = await gemini_client.aio.models.generate_content(
        model=MODEL_ID,
        contents=[
            transcribe_prompt,
            types.Part.from_bytes(
                data=audio_bytes,
                mime_type=mime_type,
            ),
        ],
        config=types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=0.4,
        ),
    )

    header = f"🎧 **Voice Note Transcription (from {source_author})**\n\n"
    await send_long_message(interaction, header + (response.text or ""))


# ==============================================================================
# 7. FRIENDLY ERROR & COOLDOWN HANDLER
# ==============================================================================
@bot.tree.error
async def on_app_command_error(
    interaction: discord.Interaction, error: app_commands.AppCommandError
):
    if isinstance(error, app_commands.CommandOnCooldown):
        msg = (
            f"⏳ **Cooldown active!** Please wait **{error.retry_after:.1f} seconds** "
            f"before using this command again."
        )
    else:
        print("⚠️ Command Error:")
        traceback.print_exc()
        real_error = getattr(error, "original", error)
        msg = (
            f"❌ **Oops! Something went wrong:**\n"
            f"```{str(real_error)[:500]}```"
        )

    if interaction.response.is_done():
        await interaction.followup.send(msg, ephemeral=True)
    else:
        await interaction.response.send_message(msg, ephemeral=True)


# ==============================================================================
# 8. START THE BOT!
# ==============================================================================
bot.run(DISCORD_TOKEN)