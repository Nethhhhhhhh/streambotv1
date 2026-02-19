import os
import requests
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import textwrap
from io import BytesIO

# Constants
FONT_URL = "https://github.com/google/fonts/raw/main/apache/roboto/Roboto-Regular.ttf"
FONT_BOLD_URL = "https://github.com/google/fonts/raw/main/apache/roboto/Roboto-Bold.ttf"
FONT_PATH = "assets/Roboto-Regular.ttf"
FONT_BOLD_PATH = "assets/Roboto-Bold.ttf"

def download_font():
    """Downloads the Roboto font if not present."""
    if not os.path.exists("assets"):
        os.makedirs("assets")
    
    if not os.path.exists(FONT_PATH):
        print(f"Downloading font from {FONT_URL}...")
        response = requests.get(FONT_URL)
        if response.status_code == 200:
            with open(FONT_PATH, "wb") as f:
                f.write(response.content)
        else:
            print("Failed to download font.")

    if not os.path.exists(FONT_BOLD_PATH):
        print(f"Downloading bold font from {FONT_BOLD_URL}...")
        response = requests.get(FONT_BOLD_URL)
        if response.status_code == 200:
            with open(FONT_BOLD_PATH, "wb") as f:
                f.write(response.content)
        else:
            print("Failed to download bold font.")

def truncate(text, length=30):
    """Truncates text to a specific length."""
    if len(text) > length:
        return text[:length] + "..."
    return text

def create_now_playing_image(thumbnail_url, title, duration_text, user_text, output_path="downloads/now_playing.jpg"):
    """
    Creates a 'Now Playing' image with text overlays.
    """
    # Ensure fonts are downloaded
    download_font()
    
    # 1. Download Thumbnail
    try:
        response = requests.get(thumbnail_url)
        img = Image.open(BytesIO(response.content)).convert("RGBA")
    except Exception as e:
        print(f"Error downloading thumbnail: {e}")
        # Create a blank black image as fallback
        img = Image.new('RGB', (1280, 720), color = 'black')
    
    # 2. Resize/Crop to 1280x720 (Standard YouTube thumbnail size)
    target_width = 1280
    target_height = 720
    img = img.resize((target_width, target_height), Image.Resampling.LANCZOS)
    
    # 3. Apply Dark Overlay (Gradient or Solid)
    # Let's add a semi-transparent black layer at the bottom for text readability
    overlay = Image.new('RGBA', img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    
    # Gradient simulation: Draw multiple rectangles with increasing opacity
    # Start from 60% height to bottom
    start_y = int(target_height * 0.6)
    for y in range(start_y, target_height):
        alpha = int(200 * (y - start_y) / (target_height - start_y)) # increasing opacity
        draw.line([(0, y), (target_width, y)], fill=(0, 0, 0, alpha))
        
    img = Image.alpha_composite(img, overlay)
    
    # 4. Draw Text
    draw = ImageDraw.Draw(img)
    
    try:
        # Load Fonts
        title_font = ImageFont.truetype(FONT_BOLD_PATH, 60)
        info_font = ImageFont.truetype(FONT_PATH, 40)
    except IOError:
        # Fallback to default if font load fails
        title_font = ImageFont.load_default()
        info_font = ImageFont.load_default()

    # Define text positions
    margin = 50
    bottom_margin = 50
    
    # User Line (Bottom)
    # Calculate text bbox
    left, top, right, bottom = draw.textbbox((0, 0), user_text, font=info_font)
    user_height = bottom - top
    user_y = target_height - bottom_margin - user_height
    
    draw.text((margin, user_y), user_text, font=info_font, fill=(200, 200, 200, 255))
    
    # Duration Line (Above User)
    left, top, right, bottom = draw.textbbox((0, 0), duration_text, font=info_font)
    duration_height = bottom - top
    duration_y = user_y - duration_height - 10 # 10px padding
    
    draw.text((margin, duration_y), duration_text, font=info_font, fill=(200, 200, 200, 255))
    
    # Title Line (Above Duration) - Handle text wrapping or truncation
    # available width
    max_text_width = target_width - (2 * margin)
    
    # Wrap title if too long
    wrapper = textwrap.TextWrapper(width=40) # Approximate char count
    word_list = wrapper.wrap(text=title)
    
    # If more than 2 lines, just take first 2 and truncate
    if len(word_list) > 2:
        word_list = word_list[:2]
        word_list[1] += "..."
        
    # Draw title lines from bottom up
    current_y = duration_y - 20 # 20px padding from duration
    
    for line in reversed(word_list):
        left, top, right, bottom = draw.textbbox((0, 0), line, font=title_font)
        line_height = bottom - top
        current_y -= line_height + 10 # line spacing
        draw.text((margin, current_y), line, font=title_font, fill=(255, 255, 255, 255))

    # 5. Save Image
    img = img.convert("RGB") # Convert back to RGB to save as JPG
    img.save(output_path)
    return output_path

if __name__ == "__main__":
    # Test
    ensure_dir = os.path.dirname("downloads/")
    if not os.path.exists(ensure_dir):
        os.makedirs(ensure_dir)
        
    create_now_playing_image(
        "https://img.youtube.com/vi/dQw4w9WgXcQ/maxresdefault.jpg",
        "Rick Astley - Never Gonna Give You Up (Official Music Video)",
        "03:32",
        "@AuthorizedUser"
    )
    print("Test image created at downloads/now_playing.jpg")
