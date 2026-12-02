"""Sung words with times from the separated vocals (ivrit-ai Hebrew Whisper, faster-whisper)."""
import json, sys, time
from faster_whisper import WhisperModel

src, out = sys.argv[1], sys.argv[2]
t0 = time.time()
model = WhisperModel('ivrit-ai/whisper-large-v3-turbo-ct2', device='cpu', compute_type='int8')
segs, info = model.transcribe(src, language='he', word_timestamps=True, beam_size=5,
                              vad_filter=True, condition_on_previous_text=False)
words = []
for s in segs:
    for w in (s.words or []):
        words.append(dict(w=w.word.strip(), s=round(w.start, 3), e=round(w.end, 3), p=round(w.probability, 3)))
json.dump(words, open(out, 'w'), ensure_ascii=False)
print(f"WHISPER words={len(words)} audio={info.duration:.0f}s took={time.time() - t0:.0f}s")
