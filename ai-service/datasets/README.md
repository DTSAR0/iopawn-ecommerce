# Evaluation data

`evaluation_queries.json` contains 20 initial intent-only examples. They have no reviewed relevance labels and cannot support retrieval accuracy claims.

`python -m scripts.generate_eval_cases datasets/generated_development.json` reads the live catalogue and creates up to eight weakly labeled queries per product. Generated examples are development data only. They may be repetitive, and their relevance labels must be reviewed before benchmark use. A catalogue with 25 products could yield 200 generated cases; the repository does not currently establish that 25 products exist.

For a held-out dataset, manually review real product IDs, verify budget and availability against a dated catalogue snapshot, add `review_status: "manually_reviewed"`, and assign `split: "held_out"`. Keep development and held-out product/query templates separate. Record the reviewer, date, catalogue snapshot, and any ambiguous labels. The benchmark refuses to report ranking scores when no reviewed relevance labels are present.
