# over-engineered-simple-calculator-minikube-version

A Kubernetes learning lab: a calculator (add, sub, mul, div) on minikube inside one EC2 instance with a desktop. It covers
Helm, Argo CD, a load balancer (MetalLB and Traefik), Prometheus, Grafana, Loki, pod scaling (HPA and k6), simulated node
scaling (Karpenter with KWOK), PostgreSQL on a persistent volume, namespaces, network policies and a service mesh (Istio and
Kiali). It is the small sibling of the `k8s` version, which runs on Amazon EKS. For learning only, not for production.

## Use

Follow the step-by-step tutorial, in Spanish: download [docs-es/tutorial.html](docs-es/tutorial.html) and open it in a browser.

## Create the instance

The stack creates its own network, a role for Session Manager and a `t4g.large` with no inbound rule. The instance stops by
itself every day at 00:00, Panama time.

```
aws cloudformation deploy --stack-name stk-useast2-oecalc-minikube-dev --region us-east-2 --profile <profile> \
  --template-file aws/templates/instance.yaml --capabilities CAPABILITY_NAMED_IAM
```

## Delete everything

This also deletes the disk, with the cluster and its database.

```
aws cloudformation delete-stack --stack-name stk-useast2-oecalc-minikube-dev --region us-east-2 --profile <profile>
```

## Layout

```
aws/templates/   the instance (CloudFormation)
src/             the calculator, one image for the four operations
chart/           Helm chart of the calculator; values.yaml turns each feature on
database/        Helm chart of PostgreSQL
gitops/          Argo CD applications
platform/        values of MetalLB, Traefik, Prometheus, Grafana, Loki, Alloy and Argo CD
load/ nodes/     load generator, simulated nodes
mesh/            values of Istio and Kiali
docs-es/         tutorial
```
