# 檔名: tts_service.py
# 說明: 此檔案整合了 TTS 模型引擎，提供一個完整的文字轉語音服務。
# 已簡化為直接音訊輸出，不包含 MinIO 上傳和 RabbitMQ 通知邏輯。

import os
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import List, Optional, Tuple

import numpy as np
import pyrubberband as pyrb
import soundfile as sf

# --- 模型相關導入 ---
import torch
from mutagen import File
from opencc import OpenCC
from pydub import AudioSegment
from snac import SNAC
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
from huggingface_hub import login

# --- Hugging Face CLI 登入 ---
# HUGGING_FACE_TOKEN = os.getenv("HUGGING_FACE_TOKEN")
HUGGING_FACE_TOKEN = "YOUR_HUGGING_FACE_TOKEN"
login(token=HUGGING_FACE_TOKEN)
# if HUGGING_FACE_TOKEN:
#     print(">>> 偵測到 Hugging Face Token，正在執行 CLI 登入...", flush=True)
#     try:
#         # 執行登入指令。check=True 會在指令失敗時拋出錯誤。
#         subprocess.run(
#             ["huggingface-cli", "login", "--token", HUGGING_FACE_TOKEN],
#             check=True,
#             capture_output=True,  # 避免將 token 顯示在日誌中
#             text=True,
#         )
#         print("Hugging Face CLI 登入成功。", flush=True)
#     except FileNotFoundError:
#         print(
#             " 警告: `huggingface-cli` 指令不存在。請確保 `huggingface-hub` 套件已安裝。",
#             flush=True,
#         )
#     except subprocess.CalledProcessError as e:
#         # 登入失敗，可能因為 token 無效
#         print(
#             f" 警告: Hugging Face CLI 登入失敗。Token 可能無效。錯誤: {e.stderr}",
#             flush=True,
#         )
# else:
#     print(">>> 未提供 Hugging Face Token，將以匿名方式進行操作。", flush=True)


# --- TTS 核心引擎 ---
class OptimizedOrpheusTTS:
    """
    經過性能優化的 TTS 生成器，採用 4-bit 量化和 torch.compile 加速。
    """

    def __init__(
        self,
        model_id: str,
        tokenizer_id: str,
        snac_id: str = "hubertsiuzdak/snac_24khz",
    ):
        print(">>> 正在初始化 Orpheus TTS 引擎 (已啟用性能優化)...", flush=True)

        compute_dtype = (
            torch.bfloat16
            if torch.cuda.is_available() and torch.cuda.is_bf16_supported()
            else torch.float16
        )

        quantization_config = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=compute_dtype,
            bnb_4bit_use_double_quant=True,
        )

        print(f">>> 使用 4-bit 量化載入，計算精度為: {compute_dtype}", flush=True)

        # 載入模型 - 修復 meta tensor 問題
        try:
            # 先嘗試使用 device_map="auto" 讓 accelerate 處理
            self.model = AutoModelForCausalLM.from_pretrained(
                model_id,
                quantization_config=quantization_config,
                device_map="auto",
                token=HUGGING_FACE_TOKEN,
                torch_dtype=compute_dtype,
            )
            print("✅ 模型使用 device_map='auto' 成功載入")

        except NotImplementedError as e:
            if "meta tensor" in str(e):
                print("⚠️ 檢測到 meta tensor 問題，使用 CPU 模式載入...")
                # 使用 CPU 模式載入，避免 meta tensor 問題
                self.model = AutoModelForCausalLM.from_pretrained(
                    model_id,
                    quantization_config=quantization_config,
                    device_map=None,  # 不使用 device_map
                    token=HUGGING_FACE_TOKEN,
                    torch_dtype=compute_dtype,
                )
                # 手動移到 CPU
                self.model = self.model.cpu()
                print("✅ 模型已載入到 CPU")
            else:
                raise e
        except Exception as e:
            print(f"⚠️ 模型載入失敗: {e}")
            raise e

        print(">>> 正在使用 torch.compile() 編譯模型以獲取極致性能...", flush=True)
        try:
            self.model = torch.compile(
                self.model, mode="reduce-overhead", fullgraph=True
            )
            print("✅ 模型編譯成功。", flush=True)
        except Exception as e:
            print(f"⚠️ 模型編譯失敗，將使用未編譯版本。錯誤: {e}", flush=True)

        # 載入 tokenizer 和 SNAC 模型
        self.tokenizer = AutoTokenizer.from_pretrained(
            tokenizer_id,
            token=HUGGING_FACE_TOKEN,
            trust_remote_code=True,
            use_fast=False,
        )
        self.snac_model = SNAC.from_pretrained(snac_id).cpu()
        self.cc = OpenCC("t2s")

        print("✅ Orpheus TTS 引擎已成功載入並優化。", flush=True)

    def _prepare_prompts_for_batch(
        self, prompts: List[str], voice: str
    ) -> Tuple[torch.Tensor, torch.Tensor]:
        simplified_prompts = [self.cc.convert(p) for p in prompts]
        formatted_prompts = [f"{voice}: " + p for p in simplified_prompts]
        start_token = torch.tensor([[128259]], dtype=torch.long)
        end_tokens = torch.tensor([[128009, 128260]], dtype=torch.long)
        all_modified_input_ids = []
        for p in formatted_prompts:
            input_ids = self.tokenizer(p, return_tensors="pt").input_ids
            modified_ids = torch.cat([start_token, input_ids, end_tokens], dim=1)
            all_modified_input_ids.append(modified_ids)
        max_length = max(ids.shape[1] for ids in all_modified_input_ids)
        all_padded_tensors, all_attention_masks = [], []
        padding_token_id = 128263
        for ids in all_modified_input_ids:
            padding_size = max_length - ids.shape[1]
            padded_tensor = torch.cat(
                [
                    torch.full((1, padding_size), padding_token_id, dtype=torch.long),
                    ids,
                ],
                dim=1,
            )
            attention_mask = torch.cat(
                [
                    torch.zeros((1, padding_size), dtype=torch.long),
                    torch.ones((1, ids.shape[1]), dtype=torch.long),
                ],
                dim=1,
            )
            all_padded_tensors.append(padded_tensor)
            all_attention_masks.append(attention_mask)
        return torch.cat(all_padded_tensors, dim=0), torch.cat(
            all_attention_masks, dim=0
        )

    def _decode_and_redistribute(
        self, generated_ids_batch: torch.Tensor
    ) -> List[torch.Tensor]:
        token_to_find, token_to_remove = 128257, 128258
        code_lists = []
        for row in generated_ids_batch:
            token_indices = (row == token_to_find).nonzero(as_tuple=True)[0]
            last_occurrence_idx = (
                token_indices[-1].item() if len(token_indices) > 0 else -1
            )
            cropped_tensor = row[last_occurrence_idx + 1 :]
            masked_row = cropped_tensor[cropped_tensor != token_to_remove]
            new_length = (masked_row.size(0) // 7) * 7
            trimmed_row = masked_row[:new_length]
            final_codes = [t.item() - 128266 for t in trimmed_row]
            code_lists.append(final_codes)
        output_waveforms = []
        for code_list in code_lists:
            if not code_list:
                output_waveforms.append(torch.tensor([]))
                continue
            layer_1, layer_2, layer_3 = [], [], []
            num_frames = len(code_list) // 7
            for i in range(num_frames):
                base = 7 * i
                layer_1.append(code_list[base])
                layer_2.append(code_list[base + 1] - 4096)
                layer_3.append(code_list[base + 2] - (2 * 4096))
                layer_3.append(code_list[base + 3] - (3 * 4096))
                layer_2.append(code_list[base + 4] - (4 * 4096))
                layer_3.append(code_list[base + 5] - (5 * 4096))
                layer_3.append(code_list[base + 6] - (6 * 4096))
            codes = [
                torch.tensor(layer, dtype=torch.int32).unsqueeze(0)
                for layer in [layer_1, layer_2, layer_3]
            ]
            with torch.no_grad():
                audio_hat = self.snac_model.decode(codes)
            output_waveforms.append(audio_hat)
        return output_waveforms

    def synthesize(
        self, prompt: str, voice: str, output_path: str, speed_rate: float = 1.0
    ):
        print(f"\n>>> 正在合成: '{prompt}'", flush=True)
        input_ids, attention_mask = self._prepare_prompts_for_batch([prompt], voice)
        input_ids, attention_mask = input_ids.to(self.model.device), attention_mask.to(
            self.model.device
        )

        with torch.no_grad():
            try:
                generated_ids = self.model.generate(
                    input_ids=input_ids,
                    attention_mask=attention_mask,
                    max_new_tokens=1200,
                    do_sample=True,
                    temperature=0.5,
                    top_p=0.6,
                    repetition_penalty=1.5,
                    eos_token_id=128258,
                    pad_token_id=128258,
                )
            except RuntimeError as e:
                if "device-side assert" in str(e):
                    print("⚠️ CUDA 錯誤，嘗試使用 CPU 模式...")
                    # 將模型移到 CPU 進行推理
                    self.model = self.model.cpu()
                    input_ids = input_ids.cpu()
                    attention_mask = attention_mask.cpu()

                    generated_ids = self.model.generate(
                        input_ids=input_ids,
                        attention_mask=attention_mask,
                        max_new_tokens=1200,
                        do_sample=True,
                        temperature=0.5,
                        top_p=0.6,
                        repetition_penalty=1.5,
                        eos_token_id=128258,
                        pad_token_id=128258,
                    )

                    # 推理完成後移回 GPU
                    if torch.cuda.is_available():
                        self.model = self.model.cuda()
                else:
                    raise e

        output_samples = self._decode_and_redistribute(generated_ids.to("cpu"))

        if output_samples and output_samples[0].numel() > 0:
            audio_numpy = output_samples[0].squeeze().numpy()
            if speed_rate != 1.0:
                print(f"   >>> 正在調整語速為: {speed_rate}x", flush=True)
                audio_numpy = pyrb.time_stretch(
                    y=audio_numpy, sr=24000, rate=speed_rate
                )

            sf.write(output_path, audio_numpy, 24000)
            print(f"✅ 音訊已成功儲存至: {output_path}", flush=True)
        else:
            print("⚠️ 警告：未生成有效音訊。", flush=True)


# --- 簡化後的 TTS 服務 ---
class OrpheusTTS:
    def __init__(self):
        # TTS 引擎設定 (從環境變數讀取)
        MODEL_ID = os.environ.get(
            "TTS_MODEL_ID", "lillianhuang/orpheus-3b-ft-0818-v2-2"
        )
        TOKENIZER_ID = os.environ.get(
            "TTS_TOKENIZER_ID", "lillianhuang/orpheus-3b-ft-0818-v2-2"
        )
        self.default_voice = os.environ.get("TTS_DEFAULT_VOICE", "湘湘")

        print(f">>> 初始化 Orpheus TTS 服務...", flush=True)
        print(f">>> 模型 ID: {MODEL_ID}", flush=True)
        print(f">>> Tokenizer ID: {TOKENIZER_ID}", flush=True)
        print(f">>> 預設語音: {self.default_voice}", flush=True)

        self.tts_engine = OptimizedOrpheusTTS(
            model_id=MODEL_ID, tokenizer_id=TOKENIZER_ID
        )

    def synthesize_text(
        self, text: str, voice: str = None, speed_rate: float = 1.0
    ) -> np.ndarray:
        """
        使用 Orpheus TTS 引擎合成文字為音訊，返回 numpy 陣列。
        已簡化為直接音訊輸出，不涉及檔案儲存。
        """
        if voice is None:
            voice = self.default_voice

        temp_audio_file = None
        try:
            # 建立臨時檔案來儲存合成的音訊
            with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp:
                temp_audio_file = tmp.name

            # 合成音訊並儲存到臨時 WAV 檔案
            self.tts_engine.synthesize(
                prompt=text,
                voice=voice,
                output_path=temp_audio_file,
                speed_rate=speed_rate,
            )

            # 讀取音訊檔案並轉換為 numpy 陣列
            if os.path.exists(temp_audio_file) and os.path.getsize(temp_audio_file) > 0:
                # 讀取 24kHz 音訊
                audio_24k, sr_24k = sf.read(temp_audio_file)

                # 重採樣到 16kHz (符合現有系統需求)
                if sr_24k != 16000:
                    import librosa

                    audio_16k = librosa.resample(
                        audio_24k, orig_sr=sr_24k, target_sr=16000
                    )
                else:
                    audio_16k = audio_24k

                print(
                    f"✅ 音訊合成成功，長度: {len(audio_16k)/16000:.2f}秒", flush=True
                )
                return audio_16k
            else:
                raise ValueError("TTS 引擎未能產出有效的音訊檔案。")

        except Exception as e:
            print(f"在 TTS 合成過程中發生錯誤: {e}", flush=True)
            raise
        # finally:
        #     # 清理臨時檔案
        #     if temp_audio_file and os.path.exists(temp_audio_file):
        #         os.remove(temp_audio_file)
        #         print(f"已刪除臨時檔案: {temp_audio_file}", flush=True)


# --- 單例實例與工廠模式 ---
_orpheus_tts_instance: Optional[OrpheusTTS] = None


def get_orpheus_tts() -> OrpheusTTS:
    """工廠函式，用於獲取 OrpheusTTS 的單例。"""
    global _orpheus_tts_instance
    if _orpheus_tts_instance is None:
        print("首次初始化 OrpheusTTS...", flush=True)
        _orpheus_tts_instance = OrpheusTTS()
    return _orpheus_tts_instance


# --- 測試區塊 ---
if __name__ == "__main__":
    print("\n--- 開始 OrpheusTTS 測試 ---")
    try:
        # 設定環境變數 (測試用)
        # os.environ["HUGGING_FACE_TOKEN"] = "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"
        os.environ["TTS_MODEL_ID"] = "TTS_MODEL_ID"
        os.environ["TTS_TOKENIZER_ID"] = "TTS_TOKENIZER_ID"
        os.environ["TTS_DEFAULT_VOICE"] = "湘湘"

        orpheus_tts = get_orpheus_tts()

        test_text = "你好，我是湘湘，很高興為您服務！"
        print(f"正在合成測試文字: '{test_text}'")

        audio_data = orpheus_tts.synthesize_text(test_text)

        print("\n--- 測試結果 ---")
        print(f"音訊長度: {len(audio_data)/16000:.2f} 秒")
        print(f"音訊形狀: {audio_data.shape}")
        print("測試成功結束。")

    except Exception as e:
        import traceback

        print(f"\n測試過程中發生錯誤: {e}")
        traceback.print_exc()
