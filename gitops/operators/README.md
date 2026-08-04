# EDC_TRANSLATION Platform Operators

This directory is the GitOps sync point for cluster operator prerequisites that
must exist before the production Helm profile is reconciled:

- CloudNativePG for Postgres clusters and backups.
- Strimzi for Kafka clusters, topics, and users.
- KEDA for queue-driven worker scaling.
- cert-manager and the selected ingress controller.
- Prometheus Operator or the selected monitoring stack.

The checked-in manifests create only the expected operator namespaces. Operator
installation remains an environment-owned step because chart versions,
registries, CRD policies, and credentials are cluster-specific. Do not treat
this directory as proof that the operators or CRDs are installed.

Operator installation is intentionally separated from the application chart so
ArgoCD can reconcile CRDs before the `edc-translation-prod` application renders
CNPG, Strimzi, and KEDA custom resources.
