# ECCO dataset card

## Human submissions per problem

| Source | What it is | Total | Per problem (min / p25 / med / p75 / max) |
|---|---|---|---|
| `edit/test` pairs | ECCO's own (slow, fast) pairs | 794 over 49 problems | 1 / 1 / 3 / 13 / 156 |
| `generate_eval` | ECCO's own spectrum | 48 091 over 48 problems | 1 / 44 / 274 / 2079 / 4170 |
| CodeNet on disk | accepted CPython 3, deduplicated — what Runtime % is computed over | 47 156 over 48 problems | 1 / 43 / 768 / 1723 / 3235 |

## Layout on disk

```
workspace/
├── ecco_dataset/b5689bf…/           # stage=download, pinned revision
│   ├── edit/test-*.parquet          # 794 pairs: input, target, problem_id
│   ├── generate/test-*.parquet      # 49 problem statements
│   ├── generate_eval/test-*.parquet # 48 rows: runtimes[], memories[], num_sol
│   └── test_cases.zip               # codenet/{public,generated}_test_cases/<problem>/
├── codenet/train-0000{0..3}-of-00004.parquet   # iNeil77/CodeNet mirror, 1.1 GB
├── ecco_usecases/                   # 49 problem directories
│   └── <problem>/submissions/*.py   # the Runtime % / Memory % spectrum
└── ecco_build/                      # stage=calibrate output; not built yet
```
