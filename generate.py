import os
import time
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from bs4 import BeautifulSoup
from datetime import datetime, timezone, timedelta
from PIL import Image, ImageDraw, ImageFont

# 螢幕解析度設定 (1072x1448 同時適用 Kindle Paperwhite 10代 與 Kobo Clara HD)
WIDTH, HEIGHT = 1072, 1448

# 台灣時區 (UTC+8)
TW_TZ = timezone(timedelta(hours=8))
now = datetime.now(TW_TZ)

FONT_REGULAR = "NotoSansTC-Regular.otf"
FONT_BOLD = "NotoSansTC-Bold.otf"

def get_session():
    session = requests.Session()
    retry = Retry(
        total=4,
        backoff_factor=2,
        status_forcelist=[429, 500, 502, 503, 504],
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    return session

http = get_session()

def ensure_fonts():
    urls = {
        FONT_REGULAR: "https://github.com/googlefonts/noto-cjk/raw/main/Sans/OTF/TraditionalChinese/NotoSansCJKtc-Regular.otf",
        FONT_BOLD: "https://github.com/googlefonts/noto-cjk/raw/main/Sans/OTF/TraditionalChinese/NotoSansCJKtc-Bold.otf"
    }
    for fname, url in urls.items():
        if not os.path.exists(fname):
            r = http.get(url, timeout=30)
            with open(fname, "wb") as f:
                f.write(r.content)

def get_weather():
    # 台北市中山區大直經緯度: 25.0815, 121.5475
    url = (
        "https://api.open-meteo.com/v1/forecast?"
        "latitude=25.0815&longitude=121.5475"
        "&current=temperature_2m,weather_code"
        "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max"
        "&timezone=Asia%2FTaipei&forecast_days=3"
    )
    return http.get(url, timeout=30).json()

def weather_code_to_text(code):
    mapping = {
        0: "晴朗", 1: "大致晴朗", 2: "多雲", 3: "陰天",
        45: "起霧", 48: "濃霧",
        51: "毛毛雨", 53: "小雨", 55: "細雨",
        61: "小雨", 63: "中雨", 65: "大雨",
        80: "短暫陣雨", 81: "陣雨", 82: "大陣雨",
        95: "雷陣雨", 96: "雷雨"
    }
    return mapping.get(code, "多雲時晴")

def get_leo_horoscope():
    # 科技紫微網 獅子座 (iAstro=4)
    url = "https://astro.click108.com.tw/daily_4.php?iAstro=4"
    headers = {"User-Agent": "Mozilla/5.0"}
    res = http.get(url, headers=headers, timeout=30)
    res.encoding = "utf-8"
    soup = BeautifulSoup(res.text, "html.parser")

    data = {
        "short_comment": "今日運勢平穩，保持自信與耐心。",
        "lucky_num": "-",
        "lucky_color": "-",
        "lucky_dir": "-",
        "lucky_time": "-",
        "overall": "",
        "love": "",
        "career": "",
        "wealth": ""
    }

    today_word = soup.select_one(".TODAY_WORD p")
    if today_word:
        data["short_comment"] = today_word.get_text(strip=True)

    lucky_boxes = soup.select(".TODAY_LUCKY .LUCKY")
    if len(lucky_boxes) >= 4:
        data["lucky_num"] = lucky_boxes[0].find("h4").get_text(strip=True) if lucky_boxes[0].find("h4") else "-"
        data["lucky_color"] = lucky_boxes[1].find("h4").get_text(strip=True) if lucky_boxes[1].find("h4") else "-"
        data["lucky_dir"] = lucky_boxes[2].find("h4").get_text(strip=True) if lucky_boxes[2].find("h4") else "-"
        data["lucky_time"] = lucky_boxes[3].find("h4").get_text(strip=True) if lucky_boxes[3].find("h4") else "-"

    content_div = soup.select_one(".TODAY_CONTENT")
    if content_div:
        paragraphs = [p.get_text(strip=True) for p in content_div.find_all("p") if p.get_text(strip=True)]
        for i, p in enumerate(paragraphs):
            if "整體運勢" in p and i + 1 < len(paragraphs):
                data["overall"] = f"{p}\n{paragraphs[i+1]}"
            elif "愛情運勢" in p and i + 1 < len(paragraphs):
                data["love"] = f"{p}\n{paragraphs[i+1]}"
            elif "事業運勢" in p and i + 1 < len(paragraphs):
                data["career"] = f"{p}\n{paragraphs[i+1]}"
            elif ("財運" in p or "財富" in p) and i + 1 < len(paragraphs):
                data["wealth"] = f"{p}\n{paragraphs[i+1]}"

    return data

def wrap_text(text, font, max_width, draw):
    lines = []
    for raw_line in text.split("\n"):
        current = ""
        for char in raw_line:
            test = current + char
            bbox = draw.textbbox((0, 0), test, font=font)
            if bbox[2] - bbox[0] <= max_width:
                current = test
            else:
                lines.append(current)
                current = char
        if current:
            lines.append(current)
    return lines

def draw_page1_weather_clock(weather):
    img = Image.new("L", (WIDTH, HEIGHT), 255)
    draw = ImageDraw.Draw(img)

    f_date = ImageFont.truetype(FONT_BOLD, 48)
    f_loc = ImageFont.truetype(FONT_REGULAR, 34)
    f_temp_big = ImageFont.truetype(FONT_BOLD, 96)
    f_card_title = ImageFont.truetype(FONT_BOLD, 38)
    f_card_body = ImageFont.truetype(FONT_REGULAR, 32)
    f_hint = ImageFont.truetype(FONT_REGULAR, 26)

    weekdays = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]
    date_str = f"{now.year} 年 {now.month} 月 {now.day} 日  {weekdays[now.weekday()]}"

    draw.text((64, 60), date_str, font=f_date, fill=0)
    draw.text((64, 130), "台北市中山區・大直", font=f_loc, fill=60)

    # 中上方留白給閱讀器本機即時繪製大時鐘
    draw.line([(64, 210), (WIDTH - 64, 210)], fill=180, width=2)
    draw.line([(64, 710), (WIDTH - 64, 710)], fill=0, width=4)

    curr_temp = round(weather["current"]["temperature_2m"])
    curr_desc = weather_code_to_text(weather["current"]["weather_code"])
    draw.text((64, 750), f"目前 {curr_temp}°C", font=f_temp_big, fill=0)
    draw.text((520, 785), curr_desc, font=f_date, fill=40)

    daily = weather["daily"]
    day_labels = ["今天", "明天", "後天"]
    card_w = (WIDTH - 128 - 40) // 3
    top_y = 920
    card_h = 410

    for i in range(3):
        x0 = 64 + i * (card_w + 20)
        x1 = x0 + card_w
        draw.rectangle([x0, top_y, x1, top_y + card_h], outline=0, width=3)

        d_date = daily["time"][i][5:].replace("-", "/")
        w_text = weather_code_to_text(daily["weather_code"][i])
        t_min = round(daily["temperature_2m_min"][i])
        t_max = round(daily["temperature_2m_max"][i])
        rain = daily["precipitation_probability_max"][i]

        draw.text((x0 + 28, top_y + 28), f"{day_labels[i]} ({d_date})", font=f_card_title, fill=0)
        draw.line([(x0 + 24, top_y + 90), (x1 - 24, top_y + 90)], fill=150, width=2)
        draw.text((x0 + 28, top_y + 120), w_text, font=f_card_title, fill=0)
        draw.text((x0 + 28, top_y + 205), f"{t_min}° ~ {t_max}°C", font=f_card_body, fill=0)
        draw.text((x0 + 28, top_y + 275), f"降雨機率 {rain}%", font=f_card_body, fill=60)

    draw.text((64, HEIGHT - 65), f"氣象更新：{now.strftime('%H:%M')}  ｜  輕觸螢幕查看今日獅子座運勢 →", font=f_hint, fill=90)
    img.save("page1_base.png")

def draw_page2_horoscope(horo):
    img = Image.new("L", (WIDTH, HEIGHT), 255)
    draw = ImageDraw.Draw(img)

    f_title = ImageFont.truetype(FONT_BOLD, 54)
    f_sub = ImageFont.truetype(FONT_REGULAR, 32)
    f_quote = ImageFont.truetype(FONT_BOLD, 34)
    f_lucky = ImageFont.truetype(FONT_BOLD, 30)
    f_sec_title = ImageFont.truetype(FONT_BOLD, 31)
    f_sec = ImageFont.truetype(FONT_REGULAR, 29)
    f_hint = ImageFont.truetype(FONT_REGULAR, 26)

    draw.text((64, 55), "今日星座運勢・獅子座", font=f_title, fill=0)
    draw.text((64, 130), f"{now.year}/{now.month}/{now.day}  科技紫微網每日解析", font=f_sub, fill=80)
    draw.line([(64, 185), (WIDTH - 64, 185)], fill=0, width=4)

    y = 212
    quote_lines = wrap_text(f"「{horo['short_comment']}」", f_quote, WIDTH - 168, draw)
    box_h = len(quote_lines) * 48 + 34
    draw.rectangle([64, y, WIDTH - 64, y + box_h], fill=240, outline=0, width=2)
    curr_y = y + 17
    for line in quote_lines:
        draw.text((84, curr_y), line, font=f_quote, fill=0)
        curr_y += 48

    y = y + box_h + 26
    col2_x = WIDTH // 2 + 20
    draw.text((64, y), f"幸運數字：{horo['lucky_num']}", font=f_lucky, fill=0)
    draw.text((col2_x, y), f"幸運顏色：{horo['lucky_color']}", font=f_lucky, fill=0)
    y += 46
    draw.text((64, y), f"開運方位：{horo['lucky_dir']}", font=f_lucky, fill=0)
    draw.text((col2_x, y), f"今日吉時：{horo['lucky_time']}", font=f_lucky, fill=0)
    y += 52
    draw.line([(64, y), (WIDTH - 64, y)], fill=150, width=2)
    y += 24

    sections = [horo["overall"], horo["love"], horo["career"], horo["wealth"]]
    for sec in sections:
        if not sec:
            continue
        lines = wrap_text(sec, f_sec, WIDTH - 128, draw)
        for idx, line in enumerate(lines):
            if y > HEIGHT - 105:
                break
            font_use = f_sec_title if idx == 0 else f_sec
            draw.text((64, y), line, font=font_use, fill=0)
            y += 41
        y += 20

    draw.text((64, HEIGHT - 65), "← 輕觸螢幕返回時鐘與天氣看板", font=f_hint, fill=90)
    img.save("page2_horoscope.png")

if __name__ == "__main__":
    ensure_fonts()
    weather_data = get_weather()
    horo_data = get_leo_horoscope()
    draw_page1_weather_clock(weather_data)
    draw_page2_horoscope(horo_data)
    print("Dashboard images generated successfully!")
