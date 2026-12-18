"""Management command to run the Slice 003 50,000-row search & typeahead p95 benchmark gate."""

from __future__ import annotations

import math
import time
import uuid
from typing import Any

from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from core.caching import bump_search_cache_generation
from library.models import SourceBook, TopicChunk
from library.search.base import SearchFilters
from library.search.embeddings import DeterministicEmbeddingProvider, get_cached_query_embedding
from library.search.postgres import get_search_backend
from taxonomy.models import TaxonomyNode

_SUBJECT_TOPICS: list[tuple[str, str, str, str]] = [
    ("mathematics", "Quadratic Equations", "द्विघात समीकरण", "dwighat samikaran"),
    ("mathematics", "Trigonometry Identities", "त्रिकोणमिति सर्वसमिका", "trikonmiti sarvsamika"),
    ("mathematics", "Linear Equations", "रैखिक समीकरण", "raikhik samikaran"),
    ("mathematics", "Arithmetic Progressions", "समांतर श्रेढ़ी", "samantar shreni"),
    ("physics", "Reflection of Light", "प्रकाश का परावर्तन", "prakash paravartan"),
    ("physics", "Electricity and Ohms Law", "विद्युत और ओम का नियम", "vidyut om niyam"),
    ("physics", "Magnetic Effects of Current", "विद्युत धारा का चुंबकीय प्रभाव", "chumbakiya prabhav"),
    ("chemistry", "Chemical Reactions", "रासायनिक अभिक्रिया", "rasayanik abhikriya"),
    ("chemistry", "Acids Bases and Salts", "अम्ल क्षारक और लवण", "aml ksharak lavan"),
    ("biology", "Life Processes Photosynthesis", "जैव प्रक्रम प्रकाश संश्लेषण", "jaiv prakram"),
]


def _percentile(samples_ms: list[float], pct: float) -> float:
    ordered = sorted(samples_ms)
    if not ordered:
        return 0.0
    idx = min(len(ordered) - 1, max(0, math.ceil((pct / 100.0) * len(ordered)) - 1))
    return ordered[idx]


class Command(BaseCommand):
    help = "Run Slice 003 synthetic 50,000-row search & typeahead p95 performance + security gate."

    def add_arguments(self, parser) -> None:
        parser.add_argument("--rows", type=int, default=50000, help="Number of TopicChunk rows.")
        parser.add_argument(
            "--iterations", type=int, default=30, help="Timed queries per benchmark mode."
        )
        parser.add_argument(
            "--cleanup",
            action="store_true",
            help="Delete synthetic benchmark books/chunks after completing.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        total_rows: int = max(100, int(options["rows"]))
        iterations: int = max(5, int(options["iterations"]))
        cleanup: bool = bool(options["cleanup"])
        run_tag = uuid.uuid4().hex[:8]

        self.stdout.write(
            f"[benchmark_search] Seeding {total_rows:,} synthetic TopicChunks (run={run_tag})..."
        )
        t_seed_start = time.perf_counter()

        board, _ = TaxonomyNode.objects.get_or_create(
            kind=TaxonomyNode.Kind.BOARD,
            slug=f"bench-cbse-{run_tag}",
            defaults={"code": f"BENCH-CBSE-{run_tag}", "name_en": "CBSE", "name_hi": "सीबीएसई"},
        )
        cls, _ = TaxonomyNode.objects.get_or_create(
            kind=TaxonomyNode.Kind.CLASS_LEVEL,
            parent=board,
            slug=f"bench-class10-{run_tag}",
            defaults={
                "code": f"BENCH-10-{run_tag}",
                "name_en": "Class 10",
                "name_hi": "कक्षा 10",
            },
        )
        subjects: dict[str, TaxonomyNode] = {}
        for subj_slug in ("mathematics", "physics", "chemistry", "biology"):
            node, _ = TaxonomyNode.objects.get_or_create(
                kind=TaxonomyNode.Kind.SUBJECT,
                parent=cls,
                slug=f"bench-{subj_slug}-{run_tag}",
                defaults={
                    "code": f"BENCH-{subj_slug[:3].upper()}-{run_tag}",
                    "name_en": subj_slug.title(),
                },
            )
            subjects[subj_slug] = node

        pub_book = SourceBook.objects.create(
            slug=f"bench-pub-{run_tag}",
            title=f"Benchmark Public Book {run_tag}",
            primary_lang="hin+eng",
            license=SourceBook.License.NCERT_OER,
            visibility=SourceBook.Visibility.PUBLIC_OPEN,
            status=SourceBook.Status.VERIFIED,
        )
        int_book = SourceBook.objects.create(
            slug=f"bench-int-{run_tag}",
            title=f"Benchmark Internal Book {run_tag}",
            primary_lang="eng",
            license=SourceBook.License.COPYRIGHTED_INTERNAL,
            visibility=SourceBook.Visibility.INTERNAL_ONLY,
            status=SourceBook.Status.VERIFIED,
        )

        # Precompute 10 distinct 384-dim embeddings (fast bulk seeding)
        provider = DeterministicEmbeddingProvider()
        template_vecs = [
            provider.embed_document(f"{en} {hi} {hinglish}")
            for _, en, hi, hinglish in _SUBJECT_TOPICS
        ]

        internal_count = max(50, total_rows // 20)  # 5% internal_only rows
        public_count = total_rows - internal_count
        secret_sentinel = f"benchsecret{run_tag}"

        batch: list[TopicChunk] = []
        batch_size = 5000
        try:
            for i in range(total_rows):
                is_internal = i >= public_count
                tpl_idx = i % len(_SUBJECT_TOPICS)
                subj_key, title_en, title_hi, hinglish = _SUBJECT_TOPICS[tpl_idx]
                subj_node = subjects[subj_key]

                if is_internal:
                    t_en = f"{title_en} {secret_sentinel} #{i}"
                    suggest = f"{title_en.lower()} {secret_sentinel} {hinglish}"
                    body = f"Internal secret {secret_sentinel} notes for {title_en}."
                    book = int_book
                    vis = SourceBook.Visibility.INTERNAL_ONLY
                else:
                    t_en = f"{title_en} Concept #{i}"
                    suggest = f"{title_en.lower()} {title_hi} {hinglish} concept {i}"
                    body = f"Detailed explanation of {title_en} ({title_hi}) with formula $x^2 + bx + c = 0$."
                    book = pub_book
                    vis = SourceBook.Visibility.PUBLIC_OPEN

                batch.append(
                    TopicChunk(
                        book=book,
                        slug=f"b-{run_tag}-{i}",
                        sort_order=i,
                        title_en=t_en,
                        title_hi=title_hi,
                        language="hin+eng" if i % 2 == 0 else "eng",
                        body_markdown=body,
                        metadata={
                            "keywords": [title_en.lower(), hinglish],
                            "summary_en": f"Summary for {title_en} concept {i}.",
                            "content_signals": {
                                "has_formulas": (i % 3 != 0),
                                "has_examples": (i % 3 == 0),
                                "has_exercises": False,
                                "diagram_count": 0,
                            },
                        },
                        search_aliases=[hinglish],
                        suggest_text=suggest,
                        tag_slugs=["exam-important"] if i % 4 == 0 else [],
                        visibility=vis,
                        board_id=board.id,
                        class_level_id=cls.id,
                        subject_id=subj_node.id,
                        difficulty=TopicChunk.Difficulty.STANDARD,
                        has_formulas=(i % 3 != 0),
                        has_examples=(i % 3 == 0),
                        embedding=template_vecs[tpl_idx],
                        status=TopicChunk.Status.VERIFIED,
                    )
                )
                if len(batch) >= batch_size:
                    TopicChunk.objects.bulk_create(batch, batch_size=batch_size)
                    batch.clear()
            if batch:
                TopicChunk.objects.bulk_create(batch, batch_size=batch_size)
                batch.clear()

            # Bulk-populate search_vector in PostgreSQL + ANALYZE so planner uses GIN & HNSW indexes
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    UPDATE library_topicchunk
                    SET search_vector =
                        setweight(to_tsvector('simple', coalesce(suggest_text, '')), 'A') ||
                        setweight(to_tsvector('simple', coalesce(body_markdown, '')), 'D')
                    WHERE book_id IN (%s, %s);
                    """,
                    [str(pub_book.id), str(int_book.id)],
                )
                cursor.execute("ANALYZE library_topicchunk;")

            seed_sec = time.perf_counter() - t_seed_start
            self.stdout.write(f"[benchmark_search] Seeded & analyzed in {seed_sec:.2f}s.")

            bump_search_cache_generation()
            backend = get_search_backend()

            # Warm query embedding cache for hybrid queries
            hybrid_queries = [
                "quadratic equations",
                "reflection of light",
                "chemical reactions",
                "dwighat samikaran",
                "electricity ohms law",
            ]
            for hq in hybrid_queries:
                get_cached_query_embedding(hq)

            # 1. Benchmark /suggest (warm + cold-mixed over distinct prefixes)
            suggest_queries = ["quad", "dwigh", "prakash", "trigon", "electr", "chemi", "photo"]
            suggest_ms: list[float] = []
            # Prime once then time iterations
            for i in range(iterations):
                q = suggest_queries[i % len(suggest_queries)]
                t0 = time.perf_counter()
                res = backend.suggest(query=q, limit=8)
                suggest_ms.append((time.perf_counter() - t0) * 1000.0)
                assert len(res.items) > 0

            # 2. Benchmark keyword + facets
            keyword_ms: list[float] = []
            for i in range(iterations):
                q = hybrid_queries[i % len(hybrid_queries)]
                t0 = time.perf_counter()
                page = backend.search(
                    SearchFilters(
                        query=q,
                        mode="keyword",
                        board=str(board.id),
                        has_formulas=True,
                        limit=20,
                    )
                )
                keyword_ms.append((time.perf_counter() - t0) * 1000.0)
                assert len(page.items) > 0

            # 3. Benchmark hybrid + facets (warm query-embedding cache)
            hybrid_ms: list[float] = []
            for i in range(iterations):
                q = hybrid_queries[i % len(hybrid_queries)]
                t0 = time.perf_counter()
                page = backend.search(
                    SearchFilters(
                        query=q,
                        mode="hybrid",
                        board=str(board.id),
                        limit=20,
                    )
                )
                hybrid_ms.append((time.perf_counter() - t0) * 1000.0)
                assert len(page.items) > 0

            # 4. Security check: zero leakage of internal_only sentinel across all modes
            leaks = 0
            for mode in ("keyword", "semantic", "hybrid"):
                p = backend.search(SearchFilters(query=secret_sentinel, mode=mode, limit=20))
                leaks += sum(1 for it in p.items if secret_sentinel in it.title.lower())
            sug_leak = backend.suggest(query=secret_sentinel, limit=8)
            leaks += len(sug_leak.items)

            p95_suggest = _percentile(suggest_ms, 95)
            p95_keyword = _percentile(keyword_ms, 95)
            p95_hybrid = _percentile(hybrid_ms, 95)

            self.stdout.write(
                f"[benchmark_search] Results ({total_rows:,} rows, {iterations} iterations):\n"
                f"  - /api/v1/search/suggest p95 : {p95_suggest:.2f} ms (gate < 20.0 ms)\n"
                f"  - /api/v1/search keyword p95 : {p95_keyword:.2f} ms (gate < 60.0 ms)\n"
                f"  - /api/v1/search hybrid  p95 : {p95_hybrid:.2f} ms (gate < 100.0 ms)\n"
                f"  - internal_only leaks        : {leaks} (gate == 0)"
            )

            failures: list[str] = []
            if p95_suggest >= 20.0:
                failures.append(f"suggest p95 {p95_suggest:.2f}ms >= 20ms")
            if p95_keyword >= 60.0:
                failures.append(f"keyword p95 {p95_keyword:.2f}ms >= 60ms")
            if p95_hybrid >= 100.0:
                failures.append(f"hybrid p95 {p95_hybrid:.2f}ms >= 100ms")
            if leaks != 0:
                failures.append(f"detected {leaks} internal_only leaks")
            if failures:
                raise CommandError("Benchmark gate failed: " + "; ".join(failures))
            self.stdout.write(self.style.SUCCESS("[benchmark_search] ALL GATES PASSED!"))
        finally:
            if cleanup:
                self.stdout.write("[benchmark_search] Cleaning up synthetic benchmark rows...")
                TopicChunk.objects.filter(book_id__in=[pub_book.id, int_book.id]).delete()
                SourceBook.objects.filter(id__in=[pub_book.id, int_book.id]).delete()
                TaxonomyNode.objects.filter(id__in=[s.id for s in subjects.values()]).delete()
                TaxonomyNode.objects.filter(id=cls.id).delete()
                TaxonomyNode.objects.filter(id=board.id).delete()
                bump_search_cache_generation()
