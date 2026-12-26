# Eliseau website

Astro-site (statisch, nginx) voor https://www.eliseau.com. Draait op de Hetzner-server (`ubuntu-2gb-hel1-JC`, k3s) in de namespace `eliseau-site`, beheerd door ArgoCD. Zelfde opzet als zinotti.

Inhoud (tekst, diensten, contact): `site/src/data/site.json`.

## Lokaal

```powershell
cd site
npm install
npm run dev      # http://localhost:4321
```

## Deploy

Push naar `main` -> GitHub Actions bouwt `ghcr.io/jc-automation-prog/eliseau-site:<sha>`, past de tag aan in `deploy/k8s/kustomization.yaml` en ArgoCD rolt uit.

Eenmalig: `kubectl apply -f deploy/argocd/eliseau-site.yaml`, het GHCR-package `eliseau-site` publiek zetten en DNS (`www.eliseau.com`, `eliseau.com` -> `37.27.85.64`, DNS only).
