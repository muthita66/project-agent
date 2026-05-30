# AI Travel Chatbot

โปรเจคนี้เป็น AI Chatbot สำหรับวางแผนทริปท่องเที่ยวภาคเหนือของประเทศไทย โดยมีทั้ง
- เซิร์ฟเวอร์ FastAPI สำหรับรับเว็บฮุคจาก LINE
- โมดูลสำหรับสร้างคำตอบทริปและเตรียมการ์ด Flex Message
- การเชื่อมต่อกับ Notion เพื่อบันทึกแผนการเดินทาง

## ฟีเจอร์หลัก

- วางแผนทริปจังหวัดภาคเหนือ เช่น เชียงใหม่ เชียงราย แม่ฮ่องสอน น่าน แพร่ ลำปาง ลำพูน พะเยา อุตรดิตถ์
- วิเคราะห์คำถามผู้ใช้เพื่อดึงข้อมูลจังหวัด ระยะเวลา งบประมาณ และสไตล์การเที่ยว
- สร้างข้อความตอบกลับพร้อมลิงก์ Google Maps
- แปลงคำแนะนำ AI เป็น LINE Flex Message
- บันทึกผลไปยัง Notion (ใช้ `NOTION_TOKEN`)

## โครงสร้างโปรเจค

- `pyproject.toml` - ข้อมูล dependency ของโปรเจค
- `trip_travel/` - แอปหลักสำหรับ FastAPI + LINE Webhook
  - `__init__.py` - สร้าง `FastAPI` app และจัดการ logic ของ LINE webhook
  - `agent.py` - ฟังก์ชันช่วยเตรียมคำแนะนำเมสเสจ, วิเคราะห์อินพุต, แปลงเป็น Flex Message
  - `main.py` - ตัวอย่าง entry point หรือโค้ดใช้งานเพิ่มเติม
- `travel_trip/` - ตัวอย่างการตั้งค่า AI prompt / Google ADK agent
  - `agent.py` - prompt สำหรับ Northern Thailand travel planner
- `README.md` - เอกสารโปรเจค

## ติดตั้ง

1. สร้าง virtual environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

2. ติดตั้ง dependency

```powershell
pip install fastapi google-adk google-genai line-bot-sdk notion-client python-dotenv uvicorn duckduckgo-search
```

> หากต้องการติดตั้ง dependency แบบครบจาก `pyproject.toml` ให้ใช้แพ็กเกจจัดการ dependency ที่รองรับ PEP 621 เช่น Poetry หรือ Pip 23+ ที่สนับสนุน pyproject

## ตัวแปรสภาพแวดล้อม (Environment Variables)

สร้างไฟล์ `.env` แล้วใส่ค่าต่อไปนี้:

```env
LINE_CHANNEL_ACCESS_TOKEN=your_line_channel_access_token
LINE_CHANNEL_SECRET=your_line_channel_secret
NOTION_TOKEN=your_notion_integration_token
```

## เรียกใช้งาน

รันเซิร์ฟเวอร์ FastAPI ด้วย Uvicorn

```powershell
uvicorn trip_travel:app --reload --host 0.0.0.0 --port 8000
```

จากนั้นตั้งค่า LINE Webhook URL ให้ชี้ไปยัง

```
https://<your-domain>/callback
```

## การใช้งาน

1. ผู้ใช้ส่งข้อความผ่าน LINE เช่น `จัดทริปน่าน 3 วัน 2 คืน งบ 5000`
2. ระบบวิเคราะห์ข้อมูลจังหวัด ระยะเวลา งบประมาณ และสไตล์การเที่ยว
3. ส่งคำตอบกลับเป็นข้อความและ Flex Message
4. บันทึกแผนไปยัง Notion (ถ้ามีการเชื่อมต่อสำเร็จ)

## หมายเหตุ

- โค้ดใน `travel_trip/agent.py` เป็นตัวอย่าง prompt สำหรับ Google ADK agent และยังไม่ได้เชื่อมต่อโดยตรงกับ LINE app
- `trip_travel/__init__.py` มีฟังก์ชัน `fetch_image_sync()` ที่ใช้ `duckduckgo_search` หากต้องการรูปภาพสถานที่
- ปรับ `NOTION_PARENT_ID` ให้ตรงกับฐานข้อมูลหรือเพจใน Notion ของคุณ

## ปรับแต่งเพิ่มเติม

ถ้าต้องการขยายโปรเจค:
- เพิ่มการรองรับจังหวัดและสไตล์การเที่ยว
- ปรับหน้า LINE webhook ให้รองรับรูปภาพและปุ่มเพิ่มเติม
- เชื่อมต่อกับฐานข้อมูลเพื่อเก็บประวัติการเดินทาง
- เพิ่มระบบตรวจสอบสภาพอากาศจริงผ่าน API

