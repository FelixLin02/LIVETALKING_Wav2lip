# 啟動 LiveTalking 服務 (使用 OrpheusTTS)

Write-Host "設定環境變數..." -ForegroundColor Green

# 設定環境變數
$env:TTS_MODEL_ID = "lillianhuang/orpheus-3b-ft-0818-v2-2"
$env:TTS_TOKENIZER_ID = "lillianhuang/orpheus-3b-ft-0818-v2-2"
$env:TTS_DEFAULT_VOICE = "湘湘"

Write-Host "啟動服務..." -ForegroundColor Green

# 啟動服務
python app.py --transport webrtc --model wav2lip --avatar_id nurse3_avatar --tts orpheus

Write-Host "服務已停止" -ForegroundColor Yellow
Read-Host "按 Enter 鍵退出"

