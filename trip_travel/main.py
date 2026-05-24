import os
import re
import asyncio
import urllib.parse
import concurrent.futures
from fastapi import FastAPI, Request, HTTPException
from linebot import LineBotApi, WebhookHandler
from linebot.exceptions import InvalidSignatureError
from linebot.models import (
    MessageEvent, TextMessage, TextSendMessage, PostbackEvent,
    TemplateSendMessage, ButtonsTemplate, PostbackAction, 
    CarouselTemplate, CarouselColumn, QuickReply, QuickReplyButton, 
    MessageAction, ImageSendMessage, FlexSendMessage
)
from dotenv import load_dotenv
from duckduckgo_search import DDGS
from trip_travel.agent import get_travel_recommendation
from notion_client import Client
from datetime import datetime

load_dotenv()

app = FastAPI()

line_bot_api = LineBotApi(os.getenv('LINE_CHANNEL_ACCESS_TOKEN'))
handler = WebhookHandler(os.getenv('LINE_CHANNEL_SECRET'))
notion = Client(auth=os.getenv("NOTION_TOKEN"))
NOTION_PARENT_ID = "302de45abe2680cd8d08e81cf3dffa1d"

# ==========================================
# 1. ส่วนเตรียม Keyword ด้วย Regex
# ==========================================
PATTERN_TRAVEL = r"(เที่ยว|ไปแอ่ว|แวะ|เดินเล่น|ชม|เดินทางไป|จัดทริป)"
PATTERN_EAT = r"(กิน|ทาน|หิว|ร้านอาหาร|คาเฟ่|ของกิน|ร้านเด็ด)"
PATTERN_STAY = r"(พัก|นอน|ที่พัก|โรงแรม|รีสอร์ท|โฮสเทล|กางเต็นท์)"
PATTERN_PROVINCE = r"(เชียงใหม่|เชียงราย|พะเยา|แพร่|น่าน|ลำพูน|ลำปาง|แม่ฮ่องสอน|อุตรดิตถ์)"
NORTH_PROVINCES = ["เชียงใหม่", "เชียงราย", "พะเยา", "แพร่", "น่าน", "ลำพูน", "ลำปาง", "แม่ฮ่องสอน", "อุตรดิตถ์"]

# รูปสถานที่ขึ้นชื่อของแต่ละจังหวัดภาคเหนือ
PROVINCE_IMAGES = {
    "เชียงใหม่": "https://image-tc.galaxy.tf/wijpeg-sxrfid5inslt46adwg0pwpho/intanon.jpg",
    "เชียงราย": "https://static.thairath.co.th/media/dFQROr7oWzulq5FZXUZ3eCq4W2ZNGTFHcpxOW5dMn4RVw5x3OFThS39r8wWqE0lPzzQ.jpg",
    "พะเยา":   "https://www.angelstartravel.com/backend/images/ContentPhoto/x5qW63HN2111202315252511.jpg",
    "แพร่":     "https://cms.dmpcdn.com/travel/2022/12/28/f2a88200-8662-11ed-b457-0f00eaa0f172_webp_original.jpg",
    "น่าน":     "https://mpics.mgronline.com/pics/Images/565000010798603.JPEG",
    "ลำพูน":   "https://f.tpkcdn.com/review-source/618bc252-ead7-956a-9005-529c5b4488ab.jpg",
    "ลำปาง":   "https://blogger.googleusercontent.com/img/b/R29vZ2xl/AVvXsEgiLUL2evcvFC0CE6aGdmHRIfduKap5ek_FSvI7RGvpLHs5Pe_OF-T5nshON080QyqISQZEZyTx3eNkfKroKzTKwvwNA4AM-MhCDQAbM9_uf5wdp19IibIJEYcVrLXGRmAup2w-nakCtkPL/s1600/unnamed+%25282%2529.jpg",
    "แม่ฮ่องสอน": "https://scontent-bkk1-1.xx.fbcdn.net/v/t39.30808-6/480942812_1240787460743097_7188720710181068501_n.jpg?_nc_cat=101&ccb=1-7&_nc_sid=7b2446&_nc_ohc=NJCa-DomG-UQ7kNvwH5zrnT&_nc_oc=AdmpJTcDhUmLrdtz_drAXohSCgoxwHY0_mqrEJa0N90sKO14KAe5cdYwUqGJ9EFL9nU&_nc_zt=23&_nc_ht=scontent-bkk1-1.xx&_nc_gid=7dk3qG29kSH1ZyeYL5VUEQ&_nc_ss=8&oh=00_Afxod-SFRMYS3kbS9MWaWtWvrMoIFwuk6CSKC5hFsD3z6g&oe=69ADFC48",
    "อุตรดิตถ์": "https://sundayz.me/wp-content/uploads/2020/07/endless-dream-phusoidao-19.jpg",
}
FALLBACK_IMAGE = "https://png.pngtree.com/element_our/png/20181217/thailand-map-png_275424.jpg"

def analyze_intent(user_text):
    """เช็คว่าผู้ใช้ต้องการจัดทริปหรือไม่ (เจอชื่อจังหวัด + คำกริยา)"""
    province_match = re.search(PATTERN_PROVINCE, user_text)
    wants_to_travel = re.search(PATTERN_TRAVEL, user_text)
    wants_to_eat = re.search(PATTERN_EAT, user_text)
    wants_to_stay = re.search(PATTERN_STAY, user_text)

    if province_match and (wants_to_travel or wants_to_eat or wants_to_stay):
        return True, province_match.group(1) 
    return False, None

def extract_trip_details(user_text):
    """ดึงข้อมูลทริปจากข้อความ เพื่อเช็คว่า user ให้ข้อมูลอะไรมาบ้าง"""
    details = {}
    
    # เช็คจำนวนวัน
    days_match = re.search(r'(\d+)\s*วัน', user_text)
    if days_match:
        details['days'] = days_match.group(1)
    
    # เช็คจำนวนคืน
    nights_match = re.search(r'(\d+)\s*คืน', user_text)
    if nights_match:
        details['nights'] = nights_match.group(1)
    
    # เช็คงบประมาณ
    budget_match = re.search(r'งบ\s*([\d,]+)', user_text)
    if budget_match:
        details['budget'] = budget_match.group(1)
    
    # เช็คสไตล์การเที่ยว
    style_keywords = ['ธรรมชาติ', 'คาเฟ่', 'สายลุย', 'ผจญภัย', 'วัด', 'สายบุญ', 
                       'ช็อปปิ้ง', 'ชิลๆ', 'ถ่ายรูป', 'สตรีทฟู้ด', 'อาหาร',
                       'ประหยัด', 'หรู', 'luxury', 'backpack']
    for kw in style_keywords:
        if kw in user_text:
            details['style'] = kw
            break
    
    return details

# ==========================================
# 2. ฟังก์ชันแปลง AI Text เป็น Flex Message Carousel
# ==========================================
def fetch_image_sync(place_name):
    """ค้นหารูปภาพสถานที่แบบฟรีและไม่ต้องใช้ API Key ผ่าน DuckDuckGo"""
    try:
        results = DDGS().images(keywords=f"{place_name} ประเทศไทย", max_results=1)
        if results and len(results) > 0:
            img_url = results[0].get('image')
            if img_url and img_url.startswith("https://"):
                return img_url
    except Exception as e:
        print(f"Image search error for {place_name}: {e}")
    
    return FALLBACK_IMAGE


def parse_recommendation_to_flex(ai_text):
    """ฟังก์ชันจับข้อความที่คั่นด้วย '---' แล้วนำมาสร้างเป็นการ์ดสวยๆ"""
    blocks = [b.strip() for b in ai_text.split("---") if b.strip()]
    bubbles = []
    
    for block in blocks[:5]: # จำกัดแค่ 5 สถานที่
        lines = [line.strip() for line in block.split('\n') if line.strip()]
        if len(lines) < 2: continue
        
        # ค้นหาข้อมูลตาม Format ที่ prompt ไว้
        place_name = lines[0].replace('*', '').replace('[', '').replace(']', '').strip()
        price = "-"
        time = "-"
        link = None
        highlight = "-"
        
        for line in lines[1:]:
            if "เรทราคา" in line: price = line.replace("💵", "").replace("เรทราคา:", "").strip()
            elif "เวลา" in line: time = line.replace("⏰", "").replace("เวลาเปิด-ปิด:", "").strip()
            #elif "พิกัด" in line: 
            #    match = re.search(r'(https?://[^\s]+)', line)
            #    if match: link = match.group(1)
            elif "จุดเด่น" in line: highlight = line.replace("🌟", "").replace("จุดเด่น:", "").strip()

        # ถ้า AI ไม่ได้ส่ง URL มา → สร้าง Google Maps Search URL อัตโนมัติจากชื่อสถานที่
        if not link:
            encoded_place = urllib.parse.quote(f"{place_name} ประเทศไทย")
            link = f"https://www.google.com/maps/search/?api=1&query={encoded_place}"

        # ค้นหารูปที่ตรงกับชื่อสถานที่นั้นๆ ผ่าน DuckDuckGo (sync)
        #image_url = fetch_image_sync(place_name)

        bubble = {
            "type": "bubble",
            "body": {
                "type": "box",
                "layout": "vertical",
                "contents": [
                    {"type": "text", "text": place_name, "weight": "bold", "size": "xl", "wrap": True},
                    {"type": "box", "layout": "baseline", "margin": "md", "contents": [
                        {"type": "text", "text": "💵", "flex": 1, "size": "sm"},
                        {"type": "text", "text": price, "wrap": True, "color": "#666666", "size": "sm", "flex": 5}
                    ]},
                    {"type": "box", "layout": "baseline", "spacing": "sm", "contents": [
                        {"type": "text", "text": "⏰", "flex": 1, "size": "sm"},
                        {"type": "text", "text": time, "wrap": True, "color": "#666666", "size": "sm", "flex": 5}
                    ]},
                    {"type": "box", "layout": "baseline", "spacing": "sm", "contents": [
                        {"type": "text", "text": "🌟", "flex": 1, "size": "sm"},
                        {"type": "text", "text": highlight, "wrap": True, "color": "#666666", "size": "sm", "flex": 5}
                    ]}
                ]
            },
            "footer": {
                "type": "box",
                "layout": "vertical",
                "spacing": "sm",
                "contents": [
                    {
                        "type": "button",
                        "style": "primary",
                        "height": "sm",
                        "color": "#00B900",
                        "action": {"type": "uri", "label": "📍 เปิด Google Maps", "uri": link}
                    }
                ]
            }
        }
        bubbles.append(bubble)
        
    if bubbles:
        return {"type": "carousel", "contents": bubbles}
    return None

def save_to_notion(title, content):
    try:
        response = notion.pages.create(
            parent={"page_id": NOTION_PARENT_ID},
            properties={
                "title": [
                    {
                        "type": "text",
                        "text": {"content": title[:100]}
                    }
                ]
            },
            children=convert_text_to_blocks(content)
        )
        return response["id"]
    except Exception as e:
        print("Notion Save Error:", e)
        return None

def convert_text_to_blocks(text):
    blocks = []
    chunk_size = 1800

    for i in range(0, len(text), chunk_size):
        chunk = text[i:i+chunk_size]
        blocks.append({
            "object": "block",
            "type": "paragraph",
            "paragraph": {
                "rich_text": [
                    {
                        "type": "text",
                        "text": {"content": chunk}
                    }
                ]
            }
        })
    return blocks
# ==========================================
# 3. Webhook Endpoint
# ==========================================
@app.post("/callback")
async def callback(request: Request):
    signature = request.headers.get('X-Line-Signature')
    body = await request.body()

    print("-----------------------------------")
    print(f"Signature ที่ได้จาก LINE: {signature}")
    print(f"Secret ที่โหลดจาก .env: {os.getenv('LINE_CHANNEL_SECRET')}")
    print("-----------------------------------")

    try:
        handler.handle(body.decode('utf-8'), signature)
    except InvalidSignatureError:
        raise HTTPException(status_code=400, detail="Invalid signature")
    return 'OK'

# ==========================================
# 4. ฟังก์ชันประมวลผล AI เบื้องหลัง (Task)
# ==========================================
async def process_ai_and_reply(reply_token, user_text, user_id="default"):
    try:
        ai_response = await get_travel_recommendation(user_text, user_id=user_id)

        # บันทึกลง Notion ทุกครั้ง
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")

        # ดึงจังหวัดจากข้อความ
        province_match = re.search(
            r"(เชียงใหม่|เชียงราย|แม่ฮ่องสอน|ลำปาง|ลำพูน|แพร่|น่าน|พะเยา|อุตรดิตถ์)",
            user_text
        )

        province = province_match.group(1) if province_match else "ภาคเหนือ"

        # ---------------------------
        # ดึงจำนวนวัน
        # ---------------------------
        days_match = re.search(r"(\d+)\s*วัน", user_text)
        days = days_match.group(1) if days_match else ""

        # ---------------------------
        # ดึงหมวดหมู่
        # ---------------------------
        category = ""

        if "ธรรมชาติ" in user_text:
            category = "ธรรมชาติ"
        elif "คาเฟ่" in user_text:
            category = "คาเฟ่"
        elif "วัด" in user_text:
            category = "วัด"
        elif "ถ่ายรูป" in user_text:
            category = "ถ่ายรูป"
        elif "ลุย" in user_text:
            category = "ผจญภัย"

        # ---------------------------
        # ตรวจโหมด
        # ---------------------------
        if days:
            title = f"ทริป{category} {days}วัน {province}"

        elif "แนะนำ" in user_text:
            title = f"แนะนำที่เที่ยว {province} {category}"

        else:
            title = f"{province} {timestamp}"

        # ---------------------------
        # บันทึก Notion
        # ---------------------------
        page_id = save_to_notion(title, ai_response)
        
        # ตรวจสอบว่า AI ตอบกลับมาในรูปแบบแนะนำสถานที่ 
        if "---" in ai_response and "พิกัด" in ai_response:
            flex_carousel = parse_recommendation_to_flex(ai_response)
            if flex_carousel:
                # ส่งกลับเป็น Flex Message Carousel เลื่อนซ้ายขวาได้
                line_bot_api.reply_message(
                    reply_token, 
                    FlexSendMessage(alt_text="แนะนำสถานที่", contents=flex_carousel)
                )
                return  
        
        if "Day" in ai_response or "Day" in ai_response:
            page_id = create_notion_page(title, ai_response)
        
        #จัดทริป หรือคุยทั่วไปให้ตอบกลับเป็น Text 
        line_bot_api.reply_message(reply_token, TextSendMessage(text=ai_response))
        
    except Exception as e:
        print(f"Error in process_ai_and_reply: {e}")
        line_bot_api.reply_message(
            reply_token, 
            TextSendMessage(text="ขออภัยเจ้า ระบบประมวลผลขัดข้องชั่วคราว ลองอีกครั้งนะคะ")
        )

# ==========================================
# 5. จัดการข้อความที่พิมพ์เข้ามา 
# ==========================================
@handler.add(MessageEvent, message=TextMessage)
def handle_message(event):
    user_text = event.message.text
    user_id = event.source.user_id
    
    if user_text in ["สวัสดี", "เมนู", "menu", "เริ่มต้น", "ทักทาย", "hello"]:
        send_main_menu(event.reply_token)
        return

    # จัดการปุ่ม MessageAction จากเมนูหลัก
    if user_text == "แนะนำสถานที่ท่องเที่ยว":
        send_province_carousel(event.reply_token)
        return
    
    if user_text == "ช่วยจัดทริปให้หน่อยค่ะ":
        prompt_text = "ให้ช่วยจัดทริปใช่ไหมคะ? บอกรายละเอียดน้องแอ่วเหนือมาได้เลยค่ะ:\n1. อยากไปจังหวัดไหน?\n2. ไปกี่วันเอ่ย?\n3. งบประมาณประมาณไหนคะ?\n4. ชอบเที่ยวสไตล์ไหน (ธรรมชาติ, คาเฟ่, สายลุย)?"
        line_bot_api.reply_message(event.reply_token, TextSendMessage(text=prompt_text))
        return

    # ดึงระบบทำงานเบื้องหลัง มาใช้งาน
    loop = asyncio.get_event_loop()

    # แนะนำ ใช้AI เลย
    if "แนะนำ" in user_text:
        loop.create_task(process_ai_and_reply(event.reply_token, user_text, user_id=user_id))
        return

    # ระบบ Keyword 
    is_trip_intent, province_found = analyze_intent(user_text)
    
    if is_trip_intent:
        # ดึงข้อมูลที่ user ให้มาแล้ว
        trip_details = extract_trip_details(user_text)
        
        # ถ้า user ให้ข้อมูลมาแล้ว (อย่างน้อยจำนวนวันหรืองบ) → ส่งไป AI เลย
        if trip_details.get('days') or trip_details.get('budget'):
            loop.create_task(process_ai_and_reply(event.reply_token, user_text, user_id=user_id))
            return
        
        # ถ้า user แค่บอกจังหวัด ไม่ให้รายละเอียด → ถาม template ตามเดิม
        target_image = PROVINCE_IMAGES.get(province_found, FALLBACK_IMAGE)
        image_message = ImageSendMessage(
            original_content_url=target_image, 
            preview_image_url=target_image
        )
        prompt_text = f"ให้น้องแอ่วเหนือช่วยจัดทริปไป '{province_found}' ใช่ไหมคะ?\nรบกวนขอข้อมูลเพิ่มเติมหน่อยเจ้า:\n\n1. ไปกี่วันเอ่ย? (เช่น 3 วัน 2 คืน)\n2. งบประมาณประมาณไหนคะ?\n3. ชอบเที่ยวสไตล์ไหน (สายธรรมชาติ, คาเฟ่, สายลุย)?"
        text_message = TextSendMessage(text=prompt_text)
        line_bot_api.reply_message(event.reply_token, [image_message, text_message])
        return

    # หากพิมพ์อย่างอื่น ให้ AI ประมวลผล (พร้อม user_id สำหรับ session)
    loop.create_task(process_ai_and_reply(event.reply_token, user_text, user_id=user_id))

# ==========================================
# 6. จัดการการกดปุ่ม (Postback Event)
# ==========================================
@handler.add(PostbackEvent)
def handle_postback(event):
    data = event.postback.data
    if data == "action=recommend_places":
        send_province_carousel(event.reply_token)
        
    elif data == "action=plan_trip":
        prompt_text = "ให้ช่วยจัดทริปใช่ไหมคะ? บอกรายละเอียดน้องแอ่วเหนือมาได้เลยค่ะ:\n1. อยากไปจังหวัดไหน?\n2. ไปกี่วันเอ่ย?\n3. งบประมาณประมาณไหนคะ?\n4. ชอบเที่ยวสไตล์ไหน (ธรรมชาติ, คาเฟ่, สายลุย)?"
        line_bot_api.reply_message(event.reply_token, TextSendMessage(text=prompt_text))
    
    elif data.startswith("province="):
        # ผู้ใช้เลือกจังหวัด -> ส่งเมนูย่อย
        province = data.split("=")[1]
        send_category_menu(event.reply_token, province)
        
    elif data.startswith("category="):
        # ผู้ใช้เลือกหมวดหมู่ -> ส่งคำถาม "ชอบสไตล์ไหนคะ?" พร้อม Quick Reply
        parts = data.split("&")
        category = parts[0].split("=")[1]
        province = parts[1].split("=")[1]
        send_style_quick_reply(event.reply_token, category, province)

    elif data.startswith("recommend"):
        parts = dict(x.split("=") for x in data.split("&")[1:])
        category = parts["category"]
        style = parts["style"]
        province = parts["province"]

    # บังคับให้ AI แค่แนะนำสถานที่
        prompt = f"""
แนะนำ{category} สไตล์{style} ในจังหวัด{province} 5 ที่

เงื่อนไข:
- ห้ามมีคำเกริ่นนำ และ ห้ามพิมพ์หัวข้อหมวดหมู่ใดๆ ทั้งสิ้น
- ให้เริ่มต้นบรรทัดแรกด้วย "ชื่อสถานที่" ทันที
- ห้ามถามข้อมูลเพิ่ม
- ตอบเป็นสถานที่อย่างเดียว
- ใส่ราคา เวลาเปิดปิด และ Google Maps
"""

    loop = asyncio.get_event_loop()
    loop.create_task(
        process_ai_and_reply(event.reply_token, prompt)
    )

def send_main_menu(reply_token):
    buttons_template = ButtonsTemplate(
        title='น้องแอ่วเหนือยินดีต้อนรับเจ้า',
        text='ให้น้องช่วยอะไรดีคะ?',
        actions=[
            MessageAction(label='แนะนำสถานที่ท่องเที่ยว', text='แนะนำสถานที่ท่องเที่ยว'),
            MessageAction(label='ช่วยจัดทริป', text='ช่วยจัดทริปให้หน่อยค่ะ')
        ]
    )
    template_message = TemplateSendMessage(alt_text='เมนูหลัก', template=buttons_template)
    line_bot_api.reply_message(reply_token, template_message)

def send_province_carousel(reply_token):
    provinces = NORTH_PROVINCES[:9]
    bubbles = []
    
    for prov in provinces:
        img_url = PROVINCE_IMAGES.get(prov, FALLBACK_IMAGE)
        bubble = {
            "type": "bubble",
            "size": "micro",
            "hero": {
                "type": "image",
                "url": img_url,
                "size": "full",
                "aspectRatio": "20:13",
                "aspectMode": "cover"
            },
            "body": {
                "type": "box",
                "layout": "vertical",
                "contents": [
                    {
                        "type": "text",
                        "text": f"จังหวัด{prov}",
                        "weight": "bold",
                        "size": "sm",
                        "wrap": True
                    },
                    {
                        "type": "text",
                        "text": f"ไปแอ่ว{prov}กันเจ้า",
                        "size": "xxs",
                        "color": "#999999",
                        "margin": "xs"
                    }
                ]
            },
            "footer": {
                "type": "box",
                "layout": "vertical",
                "contents": [
                    {
                        "type": "button",
                        "style": "primary",
                        "height": "sm",
                        "color": "#00B900",
                        "action": {
                            "type": "postback",
                            "label": "เลือก",
                            "data": f"province={prov}",
                            "displayText": f"สนใจไปจังหวัด{prov}"
                        }
                    }
                ]
            }
        }
        bubbles.append(bubble)
        
    flex_carousel = {
        "type": "carousel",
        "contents": bubbles
    }
    
    line_bot_api.reply_message(
        reply_token, 
        FlexSendMessage(alt_text="เลือกจังหวัด", contents=flex_carousel)
    )

from notion_client import Client

notion = Client(auth=os.getenv("NOTION_TOKEN"))

NOTION_PARENT_ID = "302de45abe2680cd8d08e81cf3dffa1d"

def create_notion_page(title, content):
    try:
        response = notion.pages.create(
            parent={"page_id": NOTION_PARENT_ID},
            properties={
                "title": [
                    {
                        "type": "text",
                        "text": {"content": title}
                    }
                ]
            },
            children=[
                {
                    "object": "block",
                    "type": "paragraph",
                    "paragraph": {
                        "rich_text": [
                            {
                                "type": "text",
                                "text": {"content": content[:2000]}
                            }
                        ]
                    }
                }
            ]
        )
        return response["id"]
    except Exception as e:
        print("Notion Error:", e)
        return None

def send_category_menu(reply_token, province):
    buttons_template = ButtonsTemplate(
        title=f'{province} ยินดีต้อนรับเจ้า!',
        text='เลือกหมวดหมู่ได้เลยค่ะ',
        actions=[
            PostbackAction(
                label='สถานที่ท่องเที่ยว', 
                data=f'category=attraction&province={province}', 
                display_text=f'หาที่เที่ยวในจังหวัด{province}ให้หน่อยค่ะ' # 👈
            ),
            PostbackAction(
                label='ย่านอาหาร', 
                data=f'category=food&province={province}', 
                display_text=f'แนะนำย่านอาหารในจังหวัด{province}ให้หน่อยค่ะ' # 👈
            ),
            PostbackAction(
                label='ที่พัก', 
                data=f'category=accommodation&province={province}', 
                display_text=f'หาที่พักในจังหวัด{province}ให้หน่อยค่ะ' # 👈
            )
        ]
    )
    template_message = TemplateSendMessage(alt_text='เลือกหมวดหมู่', template=buttons_template)
    line_bot_api.reply_message(reply_token, template_message)

def send_style_quick_reply(reply_token, category, province):
    if category == "attraction":
        styles = ["สายบุญ", "สายธรรมชาติ", "สายลุย", "สายคาเฟ่", "สายช็อปปิ้ง"]
        cat_th = "ที่เที่ยว"
    elif category == "food":
        styles = ["สตรีทฟู้ด", "บุฟเฟต์", "ร้านอาหารทั่วไป", "ร้านอาหารพรีเมี่ยม", "สถานบันเทิง", "คาเฟ่"]
        cat_th = "ย่านอาหาร"
    else:
        styles = ["โรงแรม", "รีสอร์ท", "โฮสเทล", "เกสต์เฮาส์", "วิลล่า", "โฮมสเตย์", "แคมป์ปิ้ง"]
        cat_th = "ที่พัก"

    items = []
    for s in styles:
        items.append(
        QuickReplyButton(
            action=PostbackAction(
                label=s,
                data=f"recommend&category={category}&style={s}&province={province}",
                displayText=f"อยากได้{cat_th}สไตล์{s}ที่{province}"
            )
        )
    )
    
    quick_reply = QuickReply(items=items)
    text_message = TextSendMessage(text="ชอบสไตล์ไหนคะ?", quick_reply=quick_reply)
    line_bot_api.reply_message(reply_token, text_message)