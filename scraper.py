import aiohttp
from bs4 import BeautifulSoup
from models import Channel, Post, Category
import asyncio
import hashlib
from datetime import datetime
from ml import NewsClassifier

MIN_TEXT_LENGTH = 100

classifier = NewsClassifier()
try:
    classifier.load_model()
except FileNotFoundError:
    classifier = None  # если модели ещё нет, категории будут "Uncategorized"

uncategorized, _ = Category.get_or_create(name="Uncategorized")

async def categorize_text(text):
    if classifier:
        predicted_name = classifier.predict(text)
        category, _ = Category.get_or_create(name=predicted_name)
        return category
    else:
        category = uncategorized
        return category
def parse_views(text):
    if not text:
        return 0
    text = text.strip().upper()
    multiplier = 1
    if text.endswith('K'):
        multiplier = 1000
        text = text[:-1]
    elif text.endswith('M'):
        multiplier = 1000000
        text = text[:-1]
    try:
        return int(float(text) * multiplier)
    except ValueError:
        return 0

async def fetch(session, url):
    async with session.get(url) as response:
        return await response.text()


async def parse_channel(channel):
    async with aiohttp.ClientSession() as session:
        html = await fetch(session, channel.url)
        soup = BeautifulSoup(html, "html.parser")

        for post_div in soup.find_all("div", class_="tgme_widget_message"):
            msg_id = post_div.get("data-post")
            surrogate_key = hashlib.sha256(f"{channel.id}_{msg_id}".encode()).hexdigest()
            if Post.select().where(Post.surrogate_key == surrogate_key).exists():
                continue

            text_block = post_div.find("div", class_="tgme_widget_message_text")
            text = text_block.get_text("\n", strip=True) if text_block else ""

            views_block = post_div.find("span", class_="tgme_widget_message_views")
            views_text = views_block.get_text(strip=True) if views_block else "0"
            views = parse_views(views_text)

            date_block = post_div.find("time", class_="time")
            date = datetime.fromisoformat(date_block["datetime"]) if date_block else datetime.now()

            category = await categorize_text(text)

            post_url = f"https://t.me/{channel.url.split('/')[-1]}/{msg_id.split('/')[-1]}"


            if text and len(text.strip()) >= MIN_TEXT_LENGTH:
                category = await categorize_text(text)
            else:
                print(f"Пост {msg_id} пропущен — слишком короткий текст")
                category = uncategorized
            Post.create(
                channel=channel,
                text=text,
                views=views,
                date=date,
                category=category,
                surrogate_key=surrogate_key,
                url=post_url
            )

        channel.last_checked = datetime.now()
        channel.save()

async def update_all_channels():
    channels = Channel.select()
    tasks = [parse_channel(ch) for ch in channels]
    await asyncio.gather(*tasks)
