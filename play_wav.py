#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
直接播放 WAV 檔案到 Avatar，跳過 TTS
"""

import requests
import sys
import os
import time
from pathlib import Path

SERVER_URL = "http://localhost:8010"
SESSION_ID = 268404  # 使用您日誌中的 sessionid


def play_wav_file(wav_file_path):
    """播放單個 WAV 檔案"""

    if not os.path.exists(wav_file_path):
        print(f"❌ 檔案不存在: {wav_file_path}")
        return False

    try:
        # 先停止當前的 TTS/音訊
        print("🛑 停止當前音訊...")
        requests.post(f"{SERVER_URL}/interrupt_talk", json={"sessionid": SESSION_ID})

        # 讀取 WAV 檔案
        with open(wav_file_path, "rb") as f:
            wav_data = f.read()

        # 發送到服務器
        files = {"file": (os.path.basename(wav_file_path), wav_data, "audio/wav")}
        data = {"sessionid": SESSION_ID}

        print(f"🎵 正在播放: {os.path.basename(wav_file_path)}")
        response = requests.post(f"{SERVER_URL}/humanaudio", files=files, data=data)

        if response.status_code == 200:
            print(f"✅ 成功開始播放: {os.path.basename(wav_file_path)}")
            return True
        else:
            print(f"❌ 播放失敗: {response.text}")
            return False

    except Exception as e:
        print(f"❌ 錯誤: {e}")
        return False


def list_available_wavs():
    """列出可用的 WAV 檔案"""
    wav_dir = Path("data/output")
    wav_files = list(wav_dir.glob("*.wav"))

    print("📁 可用的 WAV 檔案:")
    for i, wav_file in enumerate(wav_files, 1):
        file_size = wav_file.stat().st_size / 1024  # KB
        print(f"  {i}. {wav_file.name} ({file_size:.0f}KB)")

    return wav_files


def interactive_player():
    """互動式播放器"""
    print("🎤 Avatar WAV 播放器")
    print("=" * 40)

    while True:
        wav_files = list_available_wavs()

        if not wav_files:
            print("❌ 沒有找到 WAV 檔案")
            break

        print("\n選項:")
        print("  q. 退出")
        print("  r. 重新整理檔案列表")

        choice = input("\n請選擇要播放的檔案編號 (或選項): ").strip()

        if choice.lower() == "q":
            print("👋 再見！")
            break
        elif choice.lower() == "r":
            continue
        else:
            try:
                file_index = int(choice) - 1
                if 0 <= file_index < len(wav_files):
                    selected_file = wav_files[file_index]
                    play_wav_file(selected_file)
                else:
                    print("❌ 無效的選擇")
            except ValueError:
                print("❌ 請輸入有效的數字")


def batch_play_all():
    """批量播放所有 WAV 檔案"""
    wav_dir = Path("data/output")
    wav_files = sorted(list(wav_dir.glob("*.wav")))

    print(f"🎵 開始批量播放 {len(wav_files)} 個檔案...")

    for wav_file in wav_files:
        play_wav_file(wav_file)

        # 估算播放時間並等待
        file_size_kb = wav_file.stat().st_size / 1024
        estimated_duration = file_size_kb / 50  # 粗略估算（每 50KB 約 1 秒）

        print(f"⏱️  等待 {estimated_duration:.1f} 秒...")
        time.sleep(estimated_duration + 1)  # 多等 1 秒緩衝


if __name__ == "__main__":
    # 檢查服務器是否運行
    try:
        response = requests.get(f"{SERVER_URL}/", timeout=5)
        print("✅ 服務器連線正常")
    except:
        print("❌ 無法連接到服務器，請確認服務器是否在運行")
        print(f"   預期地址: {SERVER_URL}")
        sys.exit(1)

    if len(sys.argv) == 1:
        # 沒有參數，啟動互動模式
        interactive_player()
    elif len(sys.argv) == 2:
        arg = sys.argv[1]
        if arg == "--batch":
            # 批量播放模式
            batch_play_all()
        elif arg in ["關心", "開心", "斥責"]:
            # 快速播放指定情緒
            wav_file = f"data/output/{arg}.wav"
            play_wav_file(wav_file)
        else:
            # 播放指定檔案
            play_wav_file(arg)
    else:
        print("使用方式:")
        print("  python play_wav.py                    # 互動模式")
        print("  python play_wav.py <檔案路徑>          # 播放指定檔案")
        print("  python play_wav.py 關心               # 快速播放關心.wav")
        print("  python play_wav.py 開心               # 快速播放開心.wav")
        print("  python play_wav.py 斥責               # 快速播放斥責.wav")
        print("  python play_wav.py --batch            # 批量播放所有檔案")
