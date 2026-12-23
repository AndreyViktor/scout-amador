# Time per step on the M1 Mac

**2026-12-22, M1 with 16 GB, `tabela.mp4` (1080p).** "Per game" means 60 minutes at 30 fps: 108,000 frames.

**Result:** detection takes about 94–98% of the time, leaving out the overlay. Rewriting everything else in a faster language would save 6% at most.

| Step | ms per frame | Per game |
|---|---|---|
| RF-DETR Small, 736x1280 input | 291 | 8.7 h |
| RF-DETR Small, top 30% cropped, 512x1280 input | 187 | 5.6 h |
| Overlay video with `libx264`, including decoding | 22 | 40 min |
| Overlay video with the Mac's hardware encoder, including decoding | 5 | 9 min |
| Decoding with OpenCV | 3.8 | 7 min |
| Motion detection with OpenCV | 2.4–12 | 4–22 min |
| Team colour and ByteTrack, 15 players | 1.1 | 2 min |

- The two runs of motion detection disagreed, and we don't know why.
- Half precision and batches of four each saved less than 10% on the Mac.
- The crop figure is about speed only. Whether it loses high balls is experiment E1.
- **Input size:** the timing script used a 736x1280 input. For 1080p video the engine and the lab benchmark round to 704x1280, so the engine should be slightly faster than the first row.

**Not known:** speed on the L4, where faster detection makes decoding and motion matter more.
