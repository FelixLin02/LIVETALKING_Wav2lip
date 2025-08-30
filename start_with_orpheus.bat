@echo off
echo 啟動 LiveTalking 服務 (使用 OrpheusTTS)...

REM 設定環境變數
set TTS_MODEL_ID=lillianhuang/orpheus-3b-ft-0818-v2-2
set TTS_TOKENIZER_ID=lillianhuang/orpheus-3b-ft-0818-v2-2
set TTS_DEFAULT_VOICE=湘湘

REM 啟動服務
python app.py --transport webrtc --model wav2lip --avatar_id nurse3_avatar --tts orpheus

pause

