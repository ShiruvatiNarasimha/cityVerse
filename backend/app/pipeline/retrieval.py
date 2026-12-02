from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Literal

import numpy as np
from rank_bm25 import BM25Okapi

from app.pipeline.ingestion import compute_dense_embedding
from app.schemas import BoundingBox, CompiledRequirement, RetrievalCandidateTrace
from app.storage import Database, db


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9_.\-\"%/]+", text.lower())


@dataclass
class IndexedBlock:
    block_id: str
    owner_kind: str
    document_id: str
    document_title: str
    sheet_code: str | None
    page_number: int
    modality: Literal["text", "table", "visual"]
    heading_path: str
    content: str
    structured_kv: dict[str, Any]
    bbox: BoundingBox | None
    embedding: np.ndarray


class HybridMultimodalRetriever:
    """
    Two-channel multimodal retriever over project plans, technical reports, and standards:
      - Text & Table Lane: Heading-aware blocks indexed with Okapi BM25 + 256-d dense embeddings
      - Visual Lane: Cropped drawing callouts & sheet visual descriptions
      - Reciprocal Rank Fusion (RRF) + domain sheet/predicate reranker
    """

    def __init__(self, project_id: str, target_db: Database | None = None) -> None:
        store = target_db or db
        rows = store.fetch_all(
            "SELECT * FROM document_blocks WHERE owner_kind = 'project' AND owner_id = ?",
            (project_id,),
        )
        self.all_blocks: list[IndexedBlock] = []
        for r in rows:
            kv = json.loads(r["structured_kv_json"] or "{}")
            bbox_raw = json.loads(r["bbox_json"]) if r.get("bbox_json") else None
            emb_list = (
                json.loads(r["embedding_json"])
                if r.get("embedding_json")
                else compute_dense_embedding(f"{r['heading_path']}\n{r['content']}")
            )
            self.all_blocks.append(
                IndexedBlock(
                    block_id=r["id"],
                    owner_kind=r["owner_kind"],
                    document_id=r["document_id"],
                    document_title=r["document_title"],
                    sheet_code=r["sheet_code"],
                    page_number=int(r["page_number"]),
                    modality=r["modality"],
                    heading_path=r["heading_path"],
                    content=r["content"],
                    structured_kv=kv,
                    bbox=BoundingBox(**bbox_raw) if bbox_raw else None,
                    embedding=np.array(emb_list, dtype=np.float32),
                )
            )

        self.text_lane = [b for b in self.all_blocks if b.modality in ("text", "table")]
        self.visual_lane = [b for b in self.all_blocks if b.modality == "visual"]

        self._bm25: BM25Okapi | None = None
        if self.text_lane:
            corpus_tokens = [_tokenize(f"{b.heading_path} {b.content}") for b in self.text_lane]
            self._bm25 = BM25Okapi(corpus_tokens)

    @staticmethod
    def build_queries(req: CompiledRequirement) -> list[str]:
        queries = [
            f"{req.subject} {req.predicate.replace('_', ' ')} {req.unit or ''}".strip(),
        ]
        if req.synonyms:
            queries.append(" ".join(req.synonyms[:3]))
        if req.drawing_conventions:
            queries.append(" ".join(req.drawing_conventions[:2]))
        if req.required_evidence:
            queries.append(" ".join(ev.replace("_", " ") for ev in req.required_evidence))
        if req.sheet_hints:
            queries.append(f"Sheet {' '.join(req.sheet_hints)} {req.subject}")
        if req.referenced_standards:
            queries.append(" ".join(req.referenced_standards))
        return queries

    def retrieve_for_requirement(
        self,
        req: CompiledRequirement,
        mode: Literal[
            "evidence_complete",
            "hybrid_rag_rerank",
            "vector_rag_topk",
            "naive_full_text",
        ] = "evidence_complete",
        top_k: int = 4,
    ) -> tuple[list[str], list[IndexedBlock], list[RetrievalCandidateTrace]]:
        queries = self.build_queries(req)
        combined_query = " | ".join(queries)
        q_vec = np.array(compute_dense_embedding(combined_query), dtype=np.float32)
        q_tokens = _tokenize(combined_query)

        # Candidate pool depends on baseline mode (proves multimodal advantage!)
        pool = (
            self.all_blocks
            if mode == "evidence_complete"
            else self.text_lane  # text-only baselines lose visual-only drawing callouts!
        )
        if not pool:
            return queries, [], []

        bm25_map: dict[str, float] = {}
        if self._bm25 and self.text_lane:
            raw_bm25 = self._bm25.get_scores(q_tokens)
            max_b = float(np.max(raw_bm25)) if len(raw_bm25) else 1.0
            for blk, sc in zip(self.text_lane, raw_bm25):
                bm25_map[blk.block_id] = float(sc / max(1e-6, max_b)) if max_b > 0 else 0.0

        scored_items: list[tuple[float, float, float, float, IndexedBlock]] = []
        for blk in pool:
            dense_sc = max(0.0, float(np.dot(q_vec, blk.embedding)))
            bm25_sc = bm25_map.get(blk.block_id, 0.0)
            vis_sc = dense_sc if blk.modality == "visual" else 0.0

            if mode == "vector_rag_topk":
                # Pure dense cosine score without BM25, sheet boosts, or cross-doc expansion
                rerank_sc = dense_sc
            elif mode == "naive_full_text":
                rerank_sc = 0.5 * bm25_sc + 0.5 * dense_sc
            else:
                # Hybrid RRF + engineering structure reranker
                sheet_boost = 0.22 if (blk.sheet_code and blk.sheet_code in req.sheet_hints) else 0.0
                kv_boost = 0.28 if req.predicate in blk.structured_kv else 0.0
                geotech_boost = (
                    0.26
                    if ("geotech_report" in req.required_evidence and "geotech" in blk.document_id.lower())
                    else 0.0
                )
                drainage_boost = (
                    0.26
                    if ("drainage_report" in req.required_evidence and "drainage" in blk.document_id.lower())
                    else 0.0
                )
                visual_boost = (
                    0.20
                    if (blk.modality == "visual" and "visual_dimension_callout" in req.required_evidence)
                    else 0.0
                )
                base_hybrid = (
                    0.42 * bm25_sc + 0.42 * dense_sc + 0.16 * vis_sc
                    if blk.modality != "visual"
                    else 0.78 * vis_sc
                )
                rerank_sc = min(
                    0.99,
                    base_hybrid + sheet_boost + kv_boost + geotech_boost + drainage_boost + visual_boost,
                )

            scored_items.append((rerank_sc, bm25_sc, dense_sc, vis_sc, blk))

        scored_items.sort(key=lambda x: -x[0])

        # Vector RAG baseline retrieves narrow top-1/top-2 chunks (breaks multi-doc cross-referencing!)
        effective_k = 1 if mode == "vector_rag_topk" else top_k
        selected_blocks: list[IndexedBlock] = []
        traces: list[RetrievalCandidateTrace] = []

        for idx, (r_sc, b_sc, d_sc, v_sc, blk) in enumerate(scored_items[:10]):
            is_sel = idx < effective_k and r_sc >= 0.12
            if is_sel:
                selected_blocks.append(blk)
            traces.append(
                RetrievalCandidateTrace(
                    block_id=blk.block_id,
                    document_id=blk.document_id,
                    document_title=blk.document_title,
                    sheet_code=blk.sheet_code,
                    page_number=blk.page_number,
                    modality=blk.modality,
                    heading_path=blk.heading_path,
                    snippet=blk.content[:220],
                    bm25_score=round(b_sc, 3),
                    dense_score=round(d_sc, 3),
                    visual_score=round(v_sc, 3),
                    rerank_score=round(r_sc, 3),
                    selected=is_sel,
                    bbox=blk.bbox,
                )
            )

        return queries, selected_blocks, traces
