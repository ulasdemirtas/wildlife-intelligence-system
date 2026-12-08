from pathlib import Path
import csv

RESULTS = Path(
    "runs/detect/wildlife_10_baseline_v1/results.csv"
)

with RESULTS.open(newline="") as file:
    reader = csv.DictReader(file)

    rows = [
        {key.strip(): value.strip()
         for key, value in row.items()}
        for row in reader
    ]

if not rows:
    raise SystemExit("ERROR: No training records found.")

metrics = [
    "metrics/precision(B)",
    "metrics/recall(B)",
    "metrics/mAP50(B)",
    "metrics/mAP50-95(B)",
]

losses = [
    "train/box_loss",
    "train/cls_loss",
    "train/dfl_loss",
    "val/box_loss",
    "val/cls_loss",
    "val/dfl_loss",
]

required = ["epoch"] + metrics + losses

missing = [
    key for key in required
    if key not in rows[0]
]

if missing:
    raise SystemExit(
        f"Missing CSV columns: {missing}"
    )

print("=== TRAINING SUMMARY ===")
print(f"Total recorded epochs: {len(rows)}")

print("\n=== TRAINING MILESTONES ===")

print(
    f"{'Epoch':>6}"
    f"{'Precision':>12}"
    f"{'Recall':>12}"
    f"{'mAP50':>12}"
    f"{'mAP50-95':>12}"
)

milestones = {
    1, 5, 10, 20, 30, 40,
    50, 60, 70, 80, 90, 100
}

for row in rows:

    epoch = int(float(row["epoch"]))

    if epoch in milestones:

        print(
            f"{epoch:>6}"
            f"{float(row[metrics[0]]):>12.4f}"
            f"{float(row[metrics[1]]):>12.4f}"
            f"{float(row[metrics[2]]):>12.4f}"
            f"{float(row[metrics[3]]):>12.4f}"
        )

print("\n=== BEST METRIC VALUES ===")

for metric in metrics:

    best = max(
        rows,
        key=lambda row: float(row[metric])
    )

    print(
        f"{metric:<30}"
        f"{float(best[metric]):.4f}"
        f" at epoch {best['epoch']}"
    )

print("\n=== LOSS COMPARISON ===")

print(
    f"{'Loss':<25}"
    f"{'Initial':>12}"
    f"{'Final':>12}"
    f"{'Minimum':>12}"
    f"{'Min Epoch':>12}"
)

for loss in losses:

    minimum = min(
        rows,
        key=lambda row: float(row[loss])
    )

    print(
        f"{loss:<25}"
        f"{float(rows[0][loss]):>12.4f}"
        f"{float(rows[-1][loss]):>12.4f}"
        f"{float(minimum[loss]):>12.4f}"
        f"{minimum['epoch']:>12}"
    )

print("\n=== FINAL 10 EPOCHS ===")

for row in rows[-10:]:

    print(
        f"Epoch {row['epoch']:>3} | "
        f"mAP50: {float(row[metrics[2]]):.4f} | "
        f"mAP50-95: {float(row[metrics[3]]):.4f} | "
        f"Val box loss: {float(row['val/box_loss']):.4f}"
    )

print("\nAnalysis completed.")
print("No model or dataset files modified.")
