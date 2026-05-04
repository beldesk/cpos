# cpos_ai (Odoo 17)

Install: copy this folder into your Odoo `addons` path, **Update Apps List**, install **cpos AI - receipt predictions**.

Grants **POS user** create/read on `cpos.ai.receipt` so the Next.js BFF user (if it is a POS user) can insert rows. **System** has full access.

The Next.js server calls `call_kw("cpos.ai.receipt", "create", [...])` — see `apps/web/src/lib/odoo-ai-predictions.ts`.
