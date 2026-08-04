# Runbook: Strimzi/Kafka runtime evidence (`TRANSLATION_STRIMZI_KAFKA_EVIDENCE`)

Evidence class: **strimzi_kafka**
Gate env var: **`TRANSLATION_STRIMZI_KAFKA_EVIDENCE`**
Capture script: `scripts/evidence-capture/capture_strimzi_kafka.py`

This runbook produces the typed production evidence artifact that the strict
BHS gate consumes for the `strimzi-kafka` requirement
(`edc_translation/bhs_evidence.py`). The artifact proves, against a **real**
approved Strimzi/Kafka runtime:

- Kafka cluster status (Strimzi operator view)
- Kafka topic describe/list for the four contract topics
- Consumer-group lag for `edc-translation-workers`
- A retry-to-DLQ transcript (a failed segment lands in `translation-dlq`)
- A result consume transcript (`translation-results` carries result events)

> Honest scope: a valid artifact closes the `TRANSLATION_STRIMZI_KAFKA_EVIDENCE`
> blocker in the production/live lane **only because the underlying tools ran
> against real infrastructure**. It does not, by itself, raise the official BHS
> or make `claimable_100` true — that still requires every other production
> requirement plus the manual reviewed score artifact (see `BHS_STATUS.md`).

---

## 1. Prerequisites

### Tools (must be on `PATH`)
- `kubectl` (authenticated against the target cluster; the script calls
  `shutil.which` and fails closed with `MISSING: ...` if absent).
- `python` 3.11+.
- Inside the broker pod (the script `kubectl exec`s into it): `kafka-topics.sh`,
  `kafka-consumer-groups.sh`, `kafka-console-consumer.sh`. These ship in the
  Strimzi Kafka image at `/opt/kafka/bin` (already on the pod's `PATH`).

### Cluster / credentials / hardware
- A reachable Kubernetes cluster running the **Strimzi operator** with a
  **Ready** Kafka custom resource in the target namespace.
- A valid `KUBECONFIG` / context with permission to `get kafka`, `get
  kafkatopic`, and `exec` into the broker pod in that namespace.
- The four contract topics provisioned: `translation-jobs`,
  `translation-segments`, `translation-results`, `translation-dlq`.
- The `edc-translation-workers` consumer group must exist (at least one worker
  has joined / committed offsets).
- **Before capture**, drive the runtime so the DLQ and result topics contain
  real records:
  - Run a fanout so `translation-results` receives `translation.result.*`
    events.
  - Drive a segment that fails past the configured retry limit so
    `translation-dlq` receives a `translation.dead_letter.recorded` event.

### Who can provide this
- **Operator / SRE**: cluster + `kubectl` access, broker pod name, bootstrap
  service, and driving the fanout + failing segment.
- **Human reviewer**: supplies the `--reviewed-by` identity and later authors
  the independent manual review score artifact.
- **Hardware**: the real Strimzi/Kafka cluster (staging or production). No
  special GPU/legal artifact is required for this specific evidence class.

---

## 2. Inspect the artifact shape first (no cluster needed)

```bash
python scripts/evidence-capture/capture_strimzi_kafka.py \
  --dry-run --out /tmp/strimzi_kafka.json
```

This writes `/tmp/strimzi_kafka.json.sample.json`, a **clearly-marked
non-evidence** sample (`mock: true`, `environment: "local-staging-candidate"`).
The strict gate **rejects** this sample on purpose — never point the env var at
it. Use it only to review field shape.

---

## 3. Capture REAL evidence

Run from the repo root with `kubectl` pointed at the approved cluster:

```bash
python scripts/evidence-capture/capture_strimzi_kafka.py \
  --out ./.local-stack/evidence/TRANSLATION_STRIMZI_KAFKA_EVIDENCE.json \
  --namespace edc-translation \
  --cluster edc-translation-kafka \
  --bootstrap edc-translation-kafka-kafka-bootstrap:9092 \
  --broker-pod edc-translation-kafka-kafka-0 \
  --environment approved_staging \
  --reviewed-by "your-operator-id"
```

Use `--environment production` for a production cluster. Adjust `--namespace`,
`--cluster`, `--bootstrap`, and `--broker-pod` to your deployment.

What it runs (all real, all transcript-captured with SHA-256 digests):

| Command name                    | Tool                          | Purpose                              |
| ------------------------------- | ----------------------------- | ------------------------------------ |
| `kubectl_strimzi_cluster_status`| `kubectl get kafka -o yaml`   | Strimzi cluster status               |
| `kubectl_kafkatopic_list`       | `kubectl get kafkatopic`      | Topic-operator managed topics        |
| `kafka_topic_list`              | `kafka-topics.sh --list`      | Broker topic list                    |
| `kafka_topic_describe`          | `kafka-topics.sh --describe`  | Partitions/config for contract topics|
| `kafka_consumer_group_lag`      | `kafka-consumer-groups.sh`    | Lag for `edc-translation-workers`    |
| `retry_to_dlq`                  | `kafka-console-consumer.sh`   | Dead-letter records on the DLQ       |
| `result_consume`                | `kafka-console-consumer.sh`   | Result events on `translation-results` |

### Fail-closed behavior (by design)
The script exits non-zero with a `MISSING: <prereq>` message and writes **no**
artifact when:
- `kubectl` (or any required tool) is not on `PATH`.
- Any command exits non-zero or returns empty output.
- A required contract topic is absent.
- The `edc-translation-workers` group is not reported.
- No `translation.dead_letter.*` record is on the DLQ, or no
  `translation.result.*` record is on the results topic.
- `--reviewed-by` is empty or `--environment` is not approved.

It NEVER fabricates or fills placeholder values into a real artifact.

---

## 4. Plug the artifact into the gate

The script does **not** set the env var. After a successful real capture it
prints the exact lines to run yourself:

```bash
# bash / zsh
export TRANSLATION_STRIMZI_KAFKA_EVIDENCE=/abs/path/to/TRANSLATION_STRIMZI_KAFKA_EVIDENCE.json
```

```powershell
# PowerShell
$env:TRANSLATION_STRIMZI_KAFKA_EVIDENCE = "C:\abs\path\to\TRANSLATION_STRIMZI_KAFKA_EVIDENCE.json"
```

---

## 5. Confirm with the BHS CLI

```bash
python -m edc_translation.cli bhs-check
python -m edc_translation.cli bhs-run
```

`bhs-check` should now report the `strimzi-kafka` requirement as present and
valid (`typed production evidence artifact validated`). `bhs-run` reflects the
artifact in the production/live lane status. If the artifact is rejected,
`bhs-check` prints the precise reason (e.g. wrong `environment`, missing
control, bad `artifact_type`) — fix the underlying capture, do not edit the
artifact by hand.

---

## 6. Honest closure statement

This blocker is closed **only with real evidence**: a `kubectl`/`kafka-*.sh`
capture against an approved Strimzi/Kafka cluster, reviewed by a named operator.
The `--dry-run` sample is never evidence. A valid artifact here makes the
`strimzi-kafka` production requirement pass; it does **not** on its own raise
the official BHS or grant `claimable_100`, which require all other production
requirements plus an independent manual reviewed score artifact.
