# Orpheus TTS 服務

## 概述

Orpheus TTS 是一個基於 SNAC 模型的繁體中文文字轉語音服務，提供高品質的語音合成功能。

## 功能特點

- **高品質語音**: 基於 Orpheus-3B 微調模型
- **繁體中文支援**: 專為繁體中文優化
- **語音角色**: 支援「湘湘」語音角色
- **性能優化**: 使用 4-bit 量化和 torch.compile 加速
- **即時輸出**: 直接輸出音訊到現有音訊流

## 安裝與設定

### 1. 安裝依賴套件

```bash
pip install -r requirements.txt
```

### 2. 設定環境變數

複製 `env_example.txt` 為 `.env` 並填入實際值：

```bash
cp env_example.txt .env
```

編輯 `.env` 檔案：

```bash
HUGGING_FACE_TOKEN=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
TTS_MODEL_ID=lillianhuang/orpheus-3b-ft-0818-v2-2
TTS_TOKENIZER_ID=lillianhuang/orpheus-3b-ft-0818-v2-2
TTS_DEFAULT_VOICE=湘湘
```

### 3. 模型下載

首次使用時，系統會自動下載必要的模型檔案到 `models/` 目錄。

## 使用方法

### 在 AVATAR_TTS_MERGE 專案中使用

啟動時指定 TTS 類型：

```bash
python app.py --tts orpheus --model wav2lip
```

### 獨立測試

```bash
cd orpheus_tts
python tts_service.py
```

## 技術規格

- **音訊格式**: 24kHz 採樣率，16-bit 深度
- **輸出格式**: 16kHz 重採樣，符合現有系統需求
- **模型大小**: 約 3GB (4-bit 量化後)
- **記憶體需求**: 4-8GB GPU 記憶體
- **初始化時間**: 首次啟動 2-5 分鐘

## 注意事項

1. **硬體需求**: 需要 CUDA 支援的 GPU
2. **網路連線**: 首次使用需要下載模型檔案
3. **記憶體管理**: 建議使用 8GB 以上 GPU 記憶體
4. **相容性**: 與現有 Edge TTS 完全相容

## 故障排除

### 常見問題

1. **模型下載失敗**: 檢查網路連線和 Hugging Face Token
2. **記憶體不足**: 減少批次大小或使用更小的模型
3. **CUDA 錯誤**: 確認 PyTorch 版本與 CUDA 版本相容

### 日誌輸出

服務會輸出詳細的日誌資訊，包括：
- 模型載入狀態
- 音訊合成進度
- 錯誤和警告訊息

## 開發者資訊

- **基於**: beloved_grandson 專案的 TTS 服務
- **整合**: 已簡化為直接音訊輸出
- **介面**: 與現有 TTS 系統完全相容
