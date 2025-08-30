#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
快速情緒播放腳本 - 直接播放情緒音檔
"""

import requests
import sys

SERVER_URL = "http://localhost:8010"
SESSION_ID = 268404

# 情緒音檔映射
EMOTIONS = {
    "1": "關心.wav",
    "2": "開心.wav",
    "3": "斥責.wav",
    "關心": "關心.wav",
    "开心": "開心.wav",
    "开心": "開心.wav",
    "斥责": "斥責.wav",
    "斥責": "斥責.wav",
}


def play_emotion(emotion_key):
    """播放指定情緒音檔"""

    if emotion_key not in EMOTIONS:
        print(f"❌ 不支援的情緒: {emotion_key}")
        print("支援的情緒: 關心(1), 開心(2), 斥責(3)")
        return

    wav_file = f"data/output/{EMOTIONS[emotion_key]}"

    try:
        # 停止當前音訊
        requests.post(f"{SERVER_URL}/interrupt_talk", json={"sessionid": SESSION_ID})

        # 播放新音檔
        with open(wav_file, "rb") as f:
            wav_data = f.read()

        files = {"file": (EMOTIONS[emotion_key], wav_data, "audio/wav")}
        data = {"sessionid": SESSION_ID}

        response = requests.post(f"{SERVER_URL}/humanaudio", files=files, data=data)

        if response.status_code == 200:
            print(f"🎵 正在播放: {EMOTIONS[emotion_key]}")
        else:
            print(f"❌ 播放失敗: {response.text}")

    except FileNotFoundError:
        print(f"❌ 找不到檔案: {wav_file}")
    except Exception as e:
        print(f"❌ 錯誤: {e}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("🎭 快速情緒播放器")
        print("使用方式:")
        print("  python quick_emotion.py 1      # 播放關心")
        print("  python quick_emotion.py 2      # 播放開心")
        print("  python quick_emotion.py 3      # 播放斥責")
        print("  python quick_emotion.py 關心   # 播放關心")
        print("  python quick_emotion.py 開心   # 播放開心")
        print("  python quick_emotion.py 斥責   # 播放斥責")
    else:
        play_emotion(sys.argv[1])
