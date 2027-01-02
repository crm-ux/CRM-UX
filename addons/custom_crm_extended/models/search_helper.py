# -*- coding: utf-8 -*-
from odoo import fields, models


def search_non_text_fields(model, value, date_fields=(), number_fields=()):
    """Reusable pure-ORM search helper for non-text fields (Date, Datetime, Integer, Float, Monetary).
    Converts values to text temporarily ONLY during search — zero DB changes, zero raw SQL.
    Respects all Odoo record rules and access permissions automatically.
    """
    value = (value or '').strip().lower()
    if not value:
        return [('id', '=', 0)]

    fields_map = model._fields
    valid_date_fields = [f for f in date_fields if f in fields_map and fields_map[f].type in ('date', 'datetime')]
    valid_num_fields = [f for f in number_fields if f in fields_map and fields_map[f].type in ('integer', 'float', 'monetary')]
    read_fields = valid_date_fields + valid_num_fields

    if not read_fields:
        return [('id', '=', 0)]

    matched_ids = []
    for rec in model.search_read([], read_fields):
        hit = False
        for fname in valid_date_fields:
            v = rec.get(fname)
            if v:
                if hasattr(v, 'strftime'):
                    date_str = v.strftime('%d/%m/%Y %H:%M') + ' ' + v.strftime('%Y-%m-%d %H:%M')
                    if value in date_str.lower():
                        hit = True
                        break
                elif value in str(v).lower():
                    hit = True
                    break
        if not hit:
            for fname in valid_num_fields:
                v = rec.get(fname)
                if v not in (False, None):
                    if value in str(v).lower():
                        hit = True
                        break
                    if isinstance(v, float) and value in f'{v:.2f}':
                        hit = True
                        break
        if hit:
            matched_ids.append(rec['id'])

    return [('id', 'in', matched_ids)] if matched_ids else [('id', '=', 0)]


class CrmLeadExtraSearch(models.Model):
    _inherit = 'crm.lead'

    x_extra_search = fields.Char(store=False, search='_search_extra_all')

    def _search_extra_all(self, operator, value):
        return search_non_text_fields(
            self, value,
            date_fields=('create_date', 'date_deadline', 'x_quote_validity', 'x_po_date', 'my_activity_date_deadline'),
            number_fields=('expected_revenue', 'probability', 'x_lead_age_days', 'x_display_revenue'),
        )


class AmcContractExtraSearch(models.Model):
    _inherit = 'amc.contract'

    x_extra_search = fields.Char(store=False, search='_search_extra_all')

    def _search_extra_all(self, operator, value):
        return search_non_text_fields(
            self, value,
            date_fields=('date', 'warranty_start_date', 'warranty_end_date', 'contract_start_date', 'contract_end_date', 'create_date'),
            number_fields=('contract_value',),
        )


class EquipmentMasterExtraSearch(models.Model):
    _inherit = 'equipment.master'

    x_extra_search = fields.Char(store=False, search='_search_extra_all')

    def _search_extra_all(self, operator, value):
        return search_non_text_fields(
            self, value,
            date_fields=('invoice_date', 'warranty_start_date', 'warranty_end_date', 'installation_date', 'last_preventive_maintenance', 'next_preventive_maintenance', 'last_breakdown_date', 'calibration_due_date', 'create_date'),
            number_fields=(),
        )


class ServiceTicketExtraSearch(models.Model):
    _inherit = 'service.ticket'

    x_extra_search = fields.Char(store=False, search='_search_extra_all')

    def _search_extra_all(self, operator, value):
        return search_non_text_fields(
            self, value,
            date_fields=('ticket_datetime', 'visit_date', 'service_start_time', 'service_end_time', 'create_date', 'write_date'),
            number_fields=(),
        )


class ResPartnerExtraSearch(models.Model):
    _inherit = 'res.partner'

    x_extra_search = fields.Char(store=False, search='_search_extra_all')

    def _search_extra_all(self, operator, value):
        return search_non_text_fields(
            self, value,
            date_fields=('create_date',),
            number_fields=(),
        )


class ProductTemplateExtraSearch(models.Model):
    _inherit = 'product.template'

    x_extra_search = fields.Char(store=False, search='_search_extra_all')

    def _search_extra_all(self, operator, value):
        return search_non_text_fields(
            self, value,
            date_fields=('create_date',),
            number_fields=('list_price', 'standard_price'),
        )


class CrmProductStockExtraSearch(models.Model):
    _inherit = 'crm.product.stock'

    x_extra_search = fields.Char(store=False, search='_search_extra_all')

    def _search_extra_all(self, operator, value):
        return search_non_text_fields(
            self, value,
            date_fields=('last_updated_date', 'create_date'),
            number_fields=('quantity', 'safety_stock'),
        )


class CrmTaskManagementExtraSearch(models.Model):
    _inherit = 'crm.task.management'

    x_extra_search = fields.Char(store=False, search='_search_extra_all')

    def _search_extra_all(self, operator, value):
        return search_non_text_fields(
            self, value,
            date_fields=('date_assigned', 'create_date', 'deadline'),
            number_fields=(),
        )


class VoucherBatchExtraSearch(models.Model):
    _inherit = 'service.ticket.voucher.batch'

    x_extra_search = fields.Char(store=False, search='_search_extra_all')

    def _search_extra_all(self, operator, value):
        return search_non_text_fields(
            self, value,
            date_fields=('submission_date', 'expense_date', 'create_date', 'write_date'),
            number_fields=(),
        )


class CrmPersonalTodoExtraSearch(models.Model):
    _inherit = 'crm.personal.todo'

    x_extra_search = fields.Char(store=False, search='_search_extra_all')

    def _search_extra_all(self, operator, value):
        return search_non_text_fields(
            self, value,
            date_fields=('target_date', 'reminder_datetime', 'create_date'),
            number_fields=('reminder_time',),
        )
