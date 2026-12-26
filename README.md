# Eliseau

Website en facturatie-app van Eliseau VOF, gedeployed op de Hetzner-server (`ubuntu-2gb-hel1-JC`, k3s) via ArgoCD.

| Map | Inhoud | URL | Namespace |
|---|---|---|---|
| `site/` | Astro-website (statisch, nginx) | https://www.eliseau.com | `eliseau-site` |
| `app/` | Streamlit-app (facturatie, acquisitie) | https://app.eliseau.com | `eliseau-app` |
| `deploy/` | Kustomize-manifests en ArgoCD-applicaties | | |

Tekst, diensten en contactgegevens van de site: `site/src/data/site.json`.

## Lokaal

```powershell
cd site; npm install; npm run dev      # http://localhost:4321
cd app;  pip install -r requirements.txt; streamlit run app.py
```

## Deploy

Push naar `main`: GitHub Actions bouwt het image (`ghcr.io/jc-automation-prog/eliseau-site` of `eliseau-app`), past `newTag` aan in `deploy/<site|app>/k8s/kustomization.yaml` en ArgoCD rolt uit.

Eenmalig: `kubectl apply -f deploy/argocd/`, GHCR-packages publiek zetten, secret `app-secrets` (key `secrets.toml` met `app_password`) in namespace `eliseau-app` aanmaken en DNS naar `37.27.85.64` laten wijzen.
