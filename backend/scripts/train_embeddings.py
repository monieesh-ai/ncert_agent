import os
import sys
import pickle
import random
import argparse
from typing import List, Tuple

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from core.config import settings


def build_positive_pairs(metadata: List[dict], max_pairs: int = 200000) -> List[Tuple[str, str]]:
    """Create positive pairs from chunks within the same (subject, chapter)."""
    from collections import defaultdict

    buckets = defaultdict(list)
    for m in metadata:
        key = (m.get('subject'), m.get('chapter'))
        buckets[key].append(m['text'])

    pairs: List[Tuple[str, str]] = []
    for texts in buckets.values():
        if len(texts) < 2:
            continue
        # Random pairs within the bucket
        random.shuffle(texts)
        for i in range(len(texts) - 1):
            pairs.append((texts[i], texts[i + 1]))
            if len(pairs) >= max_pairs:
                return pairs

    return pairs


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--base_model', default=settings.LOCAL_EMBEDDINGS_MODEL, help='HuggingFace model to start from')
    parser.add_argument('--output_dir', default=settings.LOCAL_EMBEDDINGS_MODEL_PATH, help='Where to save the fine-tuned model')
    parser.add_argument('--epochs', type=int, default=1)
    parser.add_argument('--batch_size', type=int, default=32)
    parser.add_argument('--max_pairs', type=int, default=200000)
    args = parser.parse_args()

    print("============================================================")
    print(" NCERT Embeddings Fine-tuning")
    print("============================================================")

    metadata_path = os.path.join(settings.FAISS_INDEX_PATH, 'metadata.pkl')
    if not os.path.exists(metadata_path):
        print(f"❌ metadata.pkl not found at {metadata_path}. Run document processing first.")
        sys.exit(1)

    with open(metadata_path, 'rb') as f:
        metadata = pickle.load(f)

    print(f"📚 Loaded {len(metadata)} chunks. Building training pairs...")
    pairs = build_positive_pairs(metadata, max_pairs=args.max_pairs)
    print(f"✅ Built {len(pairs)} positive pairs")

    # Prepare sentence-transformers training
    from sentence_transformers import SentenceTransformer, InputExample, losses
    from sentence_transformers import models
    from torch.utils.data import DataLoader

    device = 'cuda' if settings.USE_GPU else 'cpu'
    model = SentenceTransformer(args.base_model, device=device)

    train_examples = [InputExample(texts=[a, b]) for a, b in pairs]
    train_dataloader = DataLoader(train_examples, shuffle=True, batch_size=args.batch_size)
    train_loss = losses.MultipleNegativesRankingLoss(model)

    warmup_steps = int(len(train_dataloader) * args.epochs * 0.1)
    print(f"🔧 Training on {len(train_examples)} examples for {args.epochs} epoch(s) ...")

    model.fit(
        train_objectives=[(train_dataloader, train_loss)],
        epochs=args.epochs,
        warmup_steps=warmup_steps,
        output_path=args.output_dir
    )

    print(f"✅ Saved fine-tuned model to: {args.output_dir}")
    print("You can switch to local embeddings by setting EMBEDDINGS_PROVIDER=local in .env")


if __name__ == '__main__':
    main()


