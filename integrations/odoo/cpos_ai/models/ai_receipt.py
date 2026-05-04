from odoo import fields, models

class CposAIReceipt(models.Model):
    _name = "cpos.ai.receipt"
    _description = "AI pipeline output (Next.js BFF + HF microservice)"
    _order = "id desc"

    name = fields.Char(required=True, index=True)
    ocr_json = fields.Text(string="LayoutLM / OCR JSON")
    tabular_json = fields.Text(string="Tabular model JSON")
    nlp_json = fields.Text(string="DistilBERT / text JSON")
    pipeline_json = fields.Text(string="Full pipeline snapshot")
    fraud_score = fields.Float()
    expense_category = fields.Char()
    sentiment = fields.Char()
