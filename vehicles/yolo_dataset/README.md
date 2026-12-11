# Vehicle-type training data

This dataset is separate from the license-plate detector dataset. Annotate
whole-vehicle bounding boxes in each frame using YOLO detection format:

```text
class_id x_center y_center width height
```

Coordinates are normalized to the image dimensions. Class IDs are defined in
`data.yaml`:

| ID | Toll vehicle class |
|---:|---|
| 0 | Car / Jeep / Van |
| 1 | LCV / Mini Bus |
| 2 | 2-Axle Truck / Bus |
| 3 | 3-Axle Vehicle |
| 4 | Multi-Axle Truck |

Place images and matching `.txt` labels in `images/train`, `labels/train`,
`images/val`, and `labels/val`. Keep frames from the same source video in only
one split to avoid near-duplicate frames inflating validation scores. Label
all vehicles of these classes visible in each selected frame.

Extract a manageable sample of frames from a video (for example, one frame per
second) before annotation:

```powershell
ffmpeg -i input.mp4 -vf fps=1 frames\frame_%06d.jpg
```

After annotating and splitting the frames, apply the database enum migration
from `backend`:

```powershell
alembic upgrade head
```

Then train from `backend` (CPU works but may be slow; use `--device 0` with a
CUDA-enabled NVIDIA PyTorch installation):

```powershell
python scripts\train_yolo.py --data ..\vehicles\yolo_dataset\data.yaml --name vehicle_type_detector --model yolov8n.pt --epochs 100 --device cpu
```

The resulting weights are written to
`plates/yolo_runs/vehicle_type_detector/weights/best.pt`.

To enable classification in the ANPR pipeline, pass the trained checkpoint
when constructing it:

```python
from app.anpr import ANPRPipeline, YoloVehicleClassifier

pipeline = ANPRPipeline(
    vehicle_classifier=YoloVehicleClassifier(
        "plates/yolo_runs/vehicle_type_detector/weights/best.pt"
    )
)
signal = pipeline.read(frame)
print(signal.vehicle_class, signal.vehicle_class_confidence)
```

The classifier returns a class and confidence alongside the plate read. Review
low-confidence results before using them to select a tariff; it does not
silently update a registered vehicle or charge a toll.
