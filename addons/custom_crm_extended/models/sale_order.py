# -*- coding: utf-8 -*-
from datetime import datetime, date, timedelta
import calendar as _calendar
from lxml import etree
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class SaleOrder(models.Model):
    """
    Extends sale.order (Quotation / Sales Order).

    Existing fields we USE (no redeclaration):
        name            - Quotation Reference
        partner_id      - Customer
        opportunity_id  - Linked CRM Lead/Opportunity  [from sale_crm]
        order_line      - Order Lines (sale.order.line)
        amount_untaxed  - Subtotal (before tax)
        amount_tax      - Tax Total
        amount_total    - Grand Total
        validity_date   - Expiration Date
        note            - Terms & Conditions
        payment_term_id - Payment Terms
        user_id         - Salesperson
        team_id         - Sales Team
        state           - Draft/Sent/Sale/Cancel
        currency_id     - Currency
    """
    _inherit = 'sale.order'

    x_assign_to_id = fields.Many2one('res.users', string='Assign To', tracking=True)

    @api.model
    def _user_can(self, perm_name, default=False):
        user = self.env.user
        if user._is_admin() or user.has_group('base.group_system'):
            return True
        if user.custom_perm_override:
            val = getattr(user, perm_name, None)
            return bool(val if val is not None else default)
        if user.crm_job_id and hasattr(user.crm_job_id, perm_name):
            return bool(getattr(user.crm_job_id, perm_name))
        val = getattr(user, perm_name, None)
        return bool(val if val is not None else default)

    @api.model
    def get_views(self, views, options=None):
        res = super(SaleOrder, self).get_views(views, options=options)
        user = self.env.user
        if not user._is_admin() and not user.has_group('base.group_system'):
            can_create = self._user_can('perm_lead_create', True)
            can_write = self._user_can('perm_lead_write', True)
            can_delete = self._user_can('perm_lead_unlink', False)

            for vtype in ['form', 'list', 'tree', 'kanban']:
                if vtype in res.get('views', {}):
                    arch_str = res['views'][vtype].get('arch')
                    if arch_str:
                        doc = etree.fromstring(arch_str)
                        if not can_create:
                            doc.attrib['create'] = 'false'
                        if not can_write:
                            doc.attrib['edit'] = 'false'
                        if not can_delete:
                            doc.attrib['delete'] = 'false'
                        res['views'][vtype]['arch'] = etree.tostring(doc, encoding='unicode')
        return res

    @api.model
    def check_access_rights(self, operation, raise_exception=True):
        user = self.env.user
        if not user._is_admin() and not user.has_group('base.group_system'):
            if operation == 'create' and not self._user_can('perm_lead_create', True):
                if raise_exception:
                    raise UserError(_("Access Denied: You do not have permission to create Quotations."))
                return False
            if operation == 'write' and not self._user_can('perm_lead_write', True):
                if raise_exception:
                    raise UserError(_("Access Denied: You do not have permission to update Quotations."))
                return False
            if operation == 'unlink' and not self._user_can('perm_lead_unlink', False):
                if raise_exception:
                    raise UserError(_("Access Denied: You do not have permission to delete Quotations."))
                return False
        return super(SaleOrder, self).check_access_rights(operation, raise_exception=raise_exception)

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if 'note' in fields_list and not res.get('note'):
            company_id = res.get('company_id') or self.env.company.id
            domain = ['|', ('company_id', '=', False), ('company_id', '=', company_id)]
            terms = self.env['sale.terms.condition'].search(domain, order='sequence, id')
            if terms:
                items = ''.join('<li>%s</li>' % (t.content or '') for t in terms)
                res['note'] = '<ol>%s</ol>' % items
            else:
                res['note'] = ''
        return res

    # ------------------------------------------------------------------
    # 1. GST TOGGLE  (With GST / Without GST) & MARGIN TOGGLE
    # ------------------------------------------------------------------
    x_gst_included = fields.Boolean(
        string='Include GST',
        default=False,
        tracking=True,
        help='Toggle to show or hide GST/tax columns on all order lines. '
             'When OFF, tax fields are hidden but not deleted.',
    )

    can_show_margin = fields.Boolean(
        string='Can Show Margin',
        compute='_compute_can_show_margin',
        store=False,
    )

    x_show_cost_profit = fields.Boolean(
        string='Show Margin',
        default=False,
        help='Toggle to show or hide Cost, Profit and Margin columns.',
    )

    def _compute_can_show_margin(self):
        can_see = self.env['res.users'].check_perm_margin()
        for rec in self:
            rec.can_show_margin = can_see

    # ------------------------------------------------------------------
    # 2. QUOTE VERSION  (v1, v2, ... - for revision tracking)
    # ------------------------------------------------------------------
    x_quote_version = fields.Integer(
        string='Quote Version',
        default=1,
        readonly=True,
        copy=False,
        tracking=True,
    )

    x_quote_version_label = fields.Char(
        string='Version',
        compute='_compute_version_label',
        store=False,
    )

    # ------------------------------------------------------------------
    # 3. FLAT DISCOUNT on the whole order (header level)
    # ------------------------------------------------------------------
    x_flat_discount = fields.Float(
        string='Flat Discount (Amount)',
        default=0.0,
        digits='Product Price',
        tracking=True,
        help='Fixed amount discount applied on the grand total.',
    )

    x_flat_discount_pct = fields.Float(
        string='Overall Discount (%)',
        default=0.0,
        digits=(5, 2),
        tracking=True,
        help='Percentage discount applied on the subtotal (before GST). '
             'Applied after all line-level discounts.',
    )

    x_amount_after_discount = fields.Monetary(
        string='Discount Amount',
        compute='_compute_discount_totals',
        store=True,
        currency_field='currency_id',
    )
    x_original_amount = fields.Monetary(
        string='Original Amount',
        compute='_compute_discount_totals',
        store=True,
        currency_field='currency_id',
    )
    x_net_total = fields.Monetary(
        string='Net Total',
        compute='_compute_discount_totals',
        store=True,
        currency_field='currency_id',
    )
    x_discount_label = fields.Char(
        string='Overall Discount Label',
        compute='_compute_discount_totals',
        store=True,
    )

    # ------------------------------------------------------------------
    # 4. PO DETAILS  (filled at PO stage, after quote is accepted)
    # ------------------------------------------------------------------
    x_invoice_number = fields.Char(string='Invoice No', tracking=True, copy=False)
    x_invoice_date = fields.Date(string='Invoice Date', tracking=True, copy=False)
    x_sales_order_number = fields.Char(string='Sales Order No', tracking=True, copy=False)
    x_uw_po_number = fields.Char(string='UW Purchase Order', tracking=True, copy=False)

    x_contact_person = fields.Char(
        string='Contact Person',
        help='Auto-filled from linked CRM lead contact name',
    )
    x_contact_person_id = fields.Many2one(
        'res.partner',
        string='Contact Person',
        domain="[('parent_id', '=', partner_id), ('is_company', '=', False)]",
        help='Select contact person from customer contacts',
        context={'show_address': False, 'no_display_parent': True},
        compute='_compute_contact_person_id',
        inverse='_inverse_contact_person_id',
        store=True,
        readonly=False,
    )

    @api.depends('opportunity_id', 'opportunity_id.partner_id', 'opportunity_id.contact_name', 'partner_id')
    def _compute_contact_person_id(self):
        for rec in self:
            if rec.x_contact_person_id:
                continue
            if not rec.opportunity_id:
                continue

            lead = rec.opportunity_id
            found_cp = False
            # 1. If lead partner itself is an individual contact under this customer
            if lead.partner_id and not lead.partner_id.is_company:
                found_cp = lead.partner_id
            # 2. Match contact under customer company (exact, case-insensitive, or ignore spacing)
            elif rec.partner_id and lead.contact_name:
                company_contacts = rec.partner_id.child_ids.filtered(lambda c: not c.is_company)
                clean_target = lead.contact_name.replace(' ', '').lower()
                for c in company_contacts:
                    if c.name and (c.name.replace(' ', '').lower() == clean_target or lead.contact_name.lower() in c.name.lower() or c.name.lower() in lead.contact_name.lower()):
                        found_cp = c
                        break
            # 3. Match any child contact by name under lead company
            elif lead.contact_name:
                clean_target = lead.contact_name.replace(' ', '').lower()
                all_candidates = self.env['res.partner'].sudo().search([('is_company', '=', False)], limit=100)
                for c in all_candidates:
                    if c.name and c.name.replace(' ', '').lower() == clean_target:
                        found_cp = c
                        break

            if found_cp:
                rec.x_contact_person_id = found_cp.id

    def _inverse_contact_person_id(self):
        pass

    def write(self, vals):
        res = super(SaleOrder, self).write(vals)
        for order in self:
            if not order.opportunity_id:
                continue

            # If partner, contact person, salesperson, or assigned person changed on quote, sync back to linked CRM Lead
            lead_sync = {}
            if not self.env.context.get('skip_lead_quote_sync'):
                if 'user_id' in vals:
                    lead_sync['user_id'] = vals['user_id']
                if 'x_assign_to_id' in vals:
                    lead_sync['x_assign_to_id'] = vals['x_assign_to_id']
            if 'partner_id' in vals and order.partner_id:
                lead_sync['partner_id'] = order.partner_id.id
                lead_sync['partner_name'] = order.partner_id.name or ''
                if order.partner_id.street:
                    lead_sync['street'] = order.partner_id.street
                if order.partner_id.street2:
                    lead_sync['street2'] = order.partner_id.street2
                if order.partner_id.city:
                    lead_sync['city'] = order.partner_id.city
                if order.partner_id.state_id:
                    lead_sync['state_id'] = order.partner_id.state_id.id
                if order.partner_id.zip:
                    lead_sync['zip'] = order.partner_id.zip

            if 'x_contact_person_id' in vals:
                cp = order.x_contact_person_id
                if cp:
                    lead_sync['contact_name'] = cp.name or ''
                    if cp.function:
                        lead_sync['function'] = cp.function
                    if cp.email:
                        lead_sync['email_from'] = cp.email
                    cp_mob = getattr(cp, 'mobile', '')
                    cp_ph = getattr(cp, 'phone', '')
                    if cp_mob:
                        lead_sync['x_mobile'] = cp_mob
                    elif cp_ph:
                        lead_sync['phone'] = cp_ph
                else:
                    lead_sync['contact_name'] = False

            if lead_sync:
                order.opportunity_id.sudo().write(lead_sync)
        return res

    x_po_number = fields.Char(
        string='PO Number',
        tracking=True,
        copy=False,
    )

    x_po_date = fields.Date(
        string='PO Date',
        tracking=True,
        copy=False,
    )

    x_po_file = fields.Binary(
        string='PO Document',
        attachment=True,
        copy=False,
    )

    x_po_filename = fields.Char(string='PO Filename')

        x_po_file_ids = fields.Many2many(
        'ir.attachment',
        'sale_order_po_attachment_rel',
        'order_id',
        'attachment_id',
        string='PO Documents',
        copy=False,
    )

    x_po_number_badges_html = fields.Html(
        string='PO Numbers',
        compute='_compute_x_po_number_badges_html',
        sanitize=False,
    )

    @api.depends('x_po_number')
    def _compute_x_po_number_badges_html(self):
        for rec in self:
            if not rec.x_po_number:
                rec.x_po_number_badges_html = False
                continue
            parts = [p.strip() for p in rec.x_po_number.split(',') if p.strip()]
            if not parts:
                rec.x_po_number_badges_html = False
                continue
            badges = [
                f'<span class="badge me-1 mb-1 px-2 py-1" style="background:#e0f2fe; color:#0b3d91; border:1px solid #bae6fd; font-size:12px; font-weight:600; border-radius:4px;">{p}</span>'
                for p in parts
            ]
            rec.x_po_number_badges_html = f'<div class="d-flex flex-wrap">{"".join(badges)}</div>'

    x_final_quote_locked = fields.Boolean(
        string='Final Quote Locked',
        default=False,
        tracking=True,
        copy=False,
        help='When True, line prices and quantities are locked. Set after PO is received.',
    )

    # ------------------------------------------------------------------
    # 5. REMARKS / HANDOFF NOTES
    # ------------------------------------------------------------------
    x_internal_remarks = fields.Text(
        string='Internal Remarks',
        help='Internal notes visible only to the sales team.',
    )

    x_service_remarks = fields.Text(
        string='Remarks for Service Team',
        help='Handoff notes when assigning to Service or After Sales.',
        tracking=True,
    )

    # ------------------------------------------------------------------
    # 6. HANDOFF ASSIGNMENT
    # ------------------------------------------------------------------
    x_assigned_to_service = fields.Many2one(
        'res.users',
        string='Assign to Service',
        tracking=True,
        domain=[('share', '=', False)],
        copy=False,
    )

    x_assigned_to_aftersales = fields.Many2one(
        'res.users',
        string='Assign to After Sales',
        tracking=True,
        domain=[('share', '=', False)],
        copy=False,
    )

    x_handoff_date = fields.Date(
        string='Handoff Date',
        tracking=True,
        copy=False,
    )

    # Draft fields for quotation wizard
    x_draft_tech_specs = fields.Html(string='Draft Technical Specs')
    x_draft_signature_photo = fields.Binary(string='Draft Signature Photo')
    x_draft_best_offer = fields.Char(string='Draft Best Offer For')
    x_draft_image_ids = fields.Many2many(
        'ir.attachment', 'sale_order_draft_image_rel',
        'order_id', 'attachment_id',
        string='Draft Quote Images'
    )
    x_draft_term_ids = fields.Many2many(
        'sale.terms.condition', 'sale_order_draft_term_rel',
        'order_id', 'term_id',
        string='Draft Selected Terms'
    )
    x_draft_gst_included = fields.Boolean(string='Draft GST Included', default=True)
    x_draft_valid_until = fields.Date(string='Draft Valid Until')
    x_draft_quote_name = fields.Char(string='Draft Quotation No')
    x_draft_contact_person = fields.Char(string='Draft Contact Person')
    x_draft_contact_function = fields.Char(string='Draft Contact Function')
    x_draft_subject = fields.Char(string='Draft Subject')
    x_draft_quote_date = fields.Date(string='Draft Quote Date')
    x_draft_buyer_name = fields.Char(string='Draft Buyer Name')

    # ------------------------------------------------------------------
    # 7. QUOTE STATUS STAGE (beyond default state)
    # ------------------------------------------------------------------
    x_quote_type = fields.Selection([
        ('lead', 'Lead Quote'),
        ('direct', 'Direct Quote'),
    ], string='Quote Type', compute='_compute_quote_type', store=True)

    @api.depends('opportunity_id')
    def _compute_quote_type(self):
        for rec in self:
            rec.x_quote_type = 'lead' if rec.opportunity_id else 'direct'

    x_quote_stage = fields.Selection(
        selection=[
            ('draft',          'New'),
            ('sent',           'Sent'),
            ('negotiation',    'Negotiation'),
            ('order_expected', 'Order Expected'),
            ('po_received',    'PO Received'),
            ('won',            'Won'),
            ('lost',           'Lost'),
        ],
        string='Quote Stage',
        default='draft',
        tracking=True,
        copy=False,
    )

    x_lost_reason = fields.Selection(
        selection=[
            ('price', 'Price too high'),
            ('competitor', 'Lost to competitor'),
            ('no_budget', 'No budget'),
            ('no_response', 'No response from customer'),
            ('other', 'Other'),
        ],
        string='Lost Reason',
        tracking=True,
        copy=False,
    )

    x_custom_invoice_status = fields.Selection([
        ('created', 'Invoice Created'),
        ('pending', 'Invoice Pending'),
    ], string='Invoice Status', compute='_compute_custom_invoice_status', store=True)

    # ==================================================================
    # COMPUTE
    # ==================================================================
    
    @api.depends('x_quote_stage', 'x_invoice_date', 'x_invoice_number', 'invoice_ids', 'invoice_ids.state', 'amount_total')
    def _compute_custom_invoice_status(self):
        for order in self:
            # Only won orders with actual billable value can have invoice status
            if order.x_quote_stage == 'won' and (order.amount_total or 0.0) > 0:
                has_inv = (
                    bool(order.x_invoice_date) or 
                    bool(order.x_invoice_number) or 
                    bool(order.invoice_ids.filtered(lambda inv: inv.state != 'cancel'))
                )
                order.x_custom_invoice_status = 'created' if has_inv else 'pending'
            else:
                order.x_custom_invoice_status = False



    @api.depends('x_quote_version')
    def _compute_version_label(self):
        for order in self:
            order.x_quote_version_label = f'v{order.x_quote_version}'

    @api.depends('amount_untaxed', 'amount_total',
                 'x_flat_discount', 'x_flat_discount_pct',
                 'order_line.price_unit', 'order_line.product_uom_qty',
                 'order_line.tax_ids', 'x_gst_included')
    def _compute_discount_totals(self):
        for order in self:
            # Step 1: subtotal after product line discounts
            subtotal_after_line_disc = order.amount_untaxed
            # Step 2: apply overall % discount on subtotal
            pct_disc = subtotal_after_line_disc * (order.x_flat_discount_pct / 100.0)
            # Step 3: apply flat amount discount
            flat_disc = order.x_flat_discount or 0.0
            # Total discount amount
            total_disc = pct_disc + flat_disc
            # Store values
            order.x_original_amount = subtotal_after_line_disc
            order.x_amount_after_discount = total_disc
            # Net after all discounts (before tax)
            net_after_discount = max(0.0, subtotal_after_line_disc - total_disc)
            # Recompute tax on the DISCOUNTED net, not on the raw pre-discount subtotal,
            # so this matches the PDF/DOCX quotation logic exactly.
            tax_rates = set()
            for line in order.order_line.filtered(lambda l: not l.display_type):
                for tax in line.tax_ids:
                    tax_rates.add(tax.amount)
            total_tax_rate = sum(tax_rates)
            tax_on_net = net_after_discount * total_tax_rate / 100.0 if (order.x_gst_included and tax_rates) else 0.0
            # Net total = discounted subtotal + tax computed on that discounted amount
            order.x_net_total = net_after_discount + tax_on_net
            order.x_discount_label = 'Overall Discount (%s%%)' % (int(order.x_flat_discount_pct) if order.x_flat_discount_pct == int(order.x_flat_discount_pct) else order.x_flat_discount_pct)
    # ==================================================================
    # ACTIONS
    # ==================================================================

    def _prepare_quote_preview_wizard_vals(self):
        """Build dictionary of values for sale.quote.preview.wizard."""
        self.ensure_one()
        company_domain = ['|', ('company_id', '=', False), ('company_id', '=', self.company_id.id)]
        all_terms = self.env['sale.terms.condition'].search(company_domain, order='sequence, id')
        saved_terms = self.env['sale.terms.condition'].search(company_domain, order='sequence, id')
        if self.note:
            try:
                from bs4 import BeautifulSoup
                soup = BeautifulSoup(self.note, 'html.parser')
                saved_contents = [li.get_text().strip() for li in soup.find_all('li')]
                if saved_contents:
                    matched = self.env['sale.terms.condition'].search([
                        ('content', 'in', saved_contents)
                    ], order='sequence, id')
                    if matched:
                        saved_terms = matched
            except Exception:
                pass

        has_draft = bool(self.x_draft_term_ids or self.x_draft_quote_name or self.x_draft_best_offer or self.x_draft_tech_specs)
        wizard_vals = {
            'order_id': self.id,
            'selected_term_ids': [(6, 0, self.x_draft_term_ids.ids)] if self.x_draft_term_ids else [(6, 0, saved_terms.ids)],            'seller_name': self.company_id.name or '',
            'buyer_name': self.x_draft_buyer_name or self.partner_id.name or '',
            'contact_person': self.x_draft_contact_person or self.x_contact_person_id.name or self.x_contact_person or '',
            'contact_function': self.x_draft_contact_function or self.x_contact_person_id.function or '',
            'quote_name': self.x_draft_quote_name or self.name or '',
            'quote_date': self.x_draft_quote_date or (self.date_order.date() if self.date_order else fields.Date.today()),
            'valid_until': self.x_draft_valid_until or self.validity_date,
            'subject': (self.x_draft_subject.strip() if (self.x_draft_subject and self.x_draft_subject.strip() != 'Quotation for Products / Services') else False) or (f"Quotation for {self.opportunity_id.name}" if self.opportunity_id else False) or 'Quotation for Products / Services',
            'x_gst_included': self.x_draft_gst_included if has_draft else self.x_gst_included,
            'best_offer_for': self.x_draft_best_offer or '',
            'technical_specs_html': self.x_draft_tech_specs or False,
            'signature_photo': self.x_draft_signature_photo or (self.user_id.x_signature_card if self.user_id else False) or self._get_default_signature_card(),
        }
        if self.x_draft_image_ids:
            wizard_vals['quote_image_ids'] = [(6, 0, self.x_draft_image_ids.ids)]
        return wizard_vals

    def action_print_custom_pdf(self):
        self.ensure_one()
        vals = self._prepare_quote_preview_wizard_vals()
        wizard = self.env['sale.quote.preview.wizard'].with_context(
            default_order_id=self.id
        ).sudo().create(vals)
        return wizard.action_print_edited_pdf()

    def _get_default_signature_card(self):
        """Return the company-level default signature card, used when neither
        a manual signature upload nor the salesperson's own profile picture
        is available. Uploaded via Settings > Companies."""
        return self.company_id.x_default_signature_card or False
    def action_preview_sale_order(self):
        self.ensure_one()
        wizard_vals = self._prepare_quote_preview_wizard_vals()
        wizard = self.env['sale.quote.preview.wizard'].with_context(
            default_order_id=self.id
        ).sudo().create(wizard_vals)
        wizard._rebuild_document_html()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Editable Quotation Preview',
            'res_model': 'sale.quote.preview.wizard',
            'res_id': wizard.id,
            'view_mode': 'form',
            'target': 'new',
        }
    def action_new_quote_version(self):
        """
        Increment version counter and reset to draft for revision.
        Called from a button on the form.
        """
        self.ensure_one()
        if self.state not in ('draft', 'sent'):
            raise UserError(
                _('You can only create a new version of a draft or sent quotation.')
            )
        self.x_quote_version += 1
        self.state = 'draft'
        self.message_post(
            body=_('New quote version created: <b>v%d</b>') % self.x_quote_version
        )

    def action_lock_final_quote(self):
        """Lock line prices after PO is received."""
        self.ensure_one()
        if not self.x_po_number:
            raise UserError(_('Please enter the PO Number before locking the final quote.'))
        self.x_final_quote_locked = True
        self.x_quote_stage = 'po_received'
        self.message_post(
            body=_('Final quote locked. PO: <b>%s</b>') % (self.x_po_number or '')
        )

    @api.onchange('x_gst_included')
    def _onchange_gst_included(self):
        """Clear taxes when GST OFF, restore default taxes when GST ON."""
        for line in self.order_line.filtered(lambda l: not l.display_type):
            if self.x_gst_included:
                if line.product_id:
                    taxes = line.product_id.taxes_id.filtered(
                        lambda t: t.company_id == self.company_id
                    )
                    line.update({'tax_ids': taxes})
            else:
                line.update({'tax_ids': [(5, 0, 0)]})

    def _apply_gst_to_lines(self):
        """Apply GST setting to all lines - called on save."""
        for line in self.order_line.filtered(lambda l: not l.display_type):
            if self.x_gst_included:
                if line.product_id and not line.tax_ids:
                    taxes = line.product_id.taxes_id.filtered(
                        lambda t: t.company_id == self.company_id
                    )
                    line.write({'tax_ids': [(6, 0, taxes.ids)]})
            else:
                line.write({'tax_ids': [(5, 0, 0)]})

    @api.onchange('x_flat_discount_pct')
    def _onchange_flat_discount_pct(self):
        """Trigger recompute of discount totals."""
        pass

    @api.onchange('order_line')
    def _onchange_order_line_clear_discount(self):
        """Clear overall discount when all lines are removed."""
        active_lines = self.order_line.filtered(lambda l: not l.display_type)
        if not active_lines:
            self.x_flat_discount_pct = 0.0
            self.x_flat_discount = 0.0



    @api.depends_context('lang')
    @api.depends('order_line.price_subtotal', 'currency_id', 'company_id', 'payment_term_id')
    def _compute_tax_totals(self):
        super()._compute_tax_totals()
        for order in self:
            if order.tax_totals and order.tax_totals.get('subtotals'):
                for subtotal in order.tax_totals['subtotals']:
                    if subtotal.get('name') == 'Untaxed Amount':
                        subtotal['name'] = 'Total Amount'

    def write(self, vals):
        result = super().write(vals)
        if not self.env.context.get('skip_lead_quote_sync') and ('user_id' in vals or 'x_assign_to_id' in vals):
            lead_sync = {}
            if 'user_id' in vals:
                lead_sync['user_id'] = vals['user_id']
            if 'x_assign_to_id' in vals:
                lead_sync['x_assign_to_id'] = vals['x_assign_to_id']
            if lead_sync:
                for order in self.sudo():
                    if order.opportunity_id:
                        order.opportunity_id.with_context(skip_lead_quote_sync=True).write(lead_sync)
        if 'x_gst_included' in vals:
            for line in self.order_line.filtered(lambda l: not l.display_type):
                if vals['x_gst_included']:
                    if line.product_id:
                        taxes = line.product_id.taxes_id.filtered(
                            lambda t: t.company_id == self.company_id
                        )
                        line.write({'tax_ids': [(6, 0, taxes.ids)]})
                else:
                    line.write({'tax_ids': [(5, 0, 0)]})

        return result

    def action_apply_overall_discount(self):
        """Apply overall discount % to all order lines and handle GST."""
        self.ensure_one()
        # Apply discount to all lines
        if self.x_flat_discount_pct:
            for line in self.order_line.filtered(lambda l: not l.display_type):
                line.discount = self.x_flat_discount_pct
        # Handle GST taxes
        for line in self.order_line.filtered(lambda l: not l.display_type):
            if self.x_gst_included:
                if line.product_id and not line.tax_ids:
                    line.tax_ids = line.product_id.taxes_id.filtered(
                        lambda t: t.company_id == self.company_id
                    )
            else:
                line.tax_ids = [(5, 0, 0)]
        self.message_post(
            body=_('Applied: Discount <b>%s%%</b>, GST <b>%s</b>') % (
                self.x_flat_discount_pct,
                'ON' if self.x_gst_included else 'OFF'
            )
        )

    def action_quotation_send(self):
        """Override default send action to mark stage as Sent immediately."""
        self.ensure_one()
        # Auto-set stage to Sent regardless of email result
        if self.x_quote_stage in ('draft', 'new', 'draft'):
            self.x_quote_stage = 'sent'
            if self.opportunity_id:
                self.opportunity_id.action_move_to_sent_sync()
        try:
            result = super().action_quotation_send()
        except Exception:
            result = {'type': 'ir.actions.act_window_close'}
        return result

    def action_cancel_form_with_confirm(self):
        """Action for Cancel button on form view with confirmation."""
        self.ensure_one()
        if self.opportunity_id:
            return {
                'type': 'ir.actions.act_window',
                'res_model': 'crm.lead',
                'res_id': self.opportunity_id.id,
                'views': [[False, 'form']],
                'target': 'current',
            }
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'sale.order',
            'views': [[False, 'list'], [False, 'form']],
            'target': 'current',
        }

    def action_move_to_negotiation_from_sent(self):
        """Move quote from Sent to Negotiation stage."""
        self.ensure_one()
        self.x_quote_stage = 'negotiation'
        self.message_post(body=_('Quote moved to <b>Negotiation</b>.'))
        if self.opportunity_id:
            self.opportunity_id.action_move_to_negotiation_sync()
        return {
            'type': 'ir.actions.client',
            'tag': 'reload',
        }

    def action_move_to_negotiation(self):
        """Move quote stage to Negotiation. Admin can move any quote, user only their own. Unlocks the quote, clears PO so it must be re-entered."""
        self.ensure_one()
        if self.env.user.id != 2 and self.user_id.id != self.env.user.id:
            raise UserError(_('You can only move your own quotes to Negotiation.'))
        self.x_quote_stage = 'negotiation'
        self.x_final_quote_locked = False
        self.x_po_number = False
        self.x_po_date = False
        self.message_post(body=_('Quote moved back to <b>Negotiation</b>, unlocked, and PO number cleared.'))
        if self.opportunity_id:
            self.opportunity_id.action_move_to_negotiation_sync()
        return {
            'type': 'ir.actions.client',
            'tag': 'reload',
        }

    def action_admin_move_back(self):
        self.ensure_one()
        stage_order = ['draft', 'sent', 'negotiation', 'order_expected', 'won']
        current = self.x_quote_stage
        if current in stage_order:
            idx = stage_order.index(current)
            if idx > 0:
                prev_stage = stage_order[idx - 1]
                self.x_quote_stage = prev_stage
                self.x_final_quote_locked = False
                if current == 'won':
                    self.x_po_number = False
                    self.x_po_date = False
                self.message_post(body=_('Quote moved back to <b>%s</b>.') % prev_stage.replace('_', ' ').title())
                if self.opportunity_id:
                    sync_map = {
                        'draft': 30, 'sent': 35, 'negotiation': 40,
                        'order_expected': 50, 'won': 90
                    }
                    seq = sync_map.get(prev_stage)
                    if seq:
                        stage = self.opportunity_id._get_stage_by_sequence(seq)
                        if stage:
                            vals_to_write = {'stage_id': stage.id}
                            if current == 'won':
                                vals_to_write['x_po_number'] = False
                                vals_to_write['x_po_date'] = False
                            self.opportunity_id.with_context(bypass_stage_lock=True).write(vals_to_write)
        return {
            'type': 'ir.actions.client',
            'tag': 'reload',
        }

    def action_move_to_order_expected(self):
        self.ensure_one()
        if self.env.user.id != 2 and self.user_id.id != self.env.user.id:
            raise UserError(_('You can only move your own quotes.'))
        self.x_quote_stage = 'order_expected'
        self.message_post(body=_('Quote moved to <b>Order Expected</b>.'))
        if self.opportunity_id:
            self.opportunity_id.action_move_to_order_expected_sync()

    def action_mark_won(self):
        """Mark quote as Won - opens PO entry popup if PO number missing, else confirms directly."""
        self.ensure_one()
        if not self.order_line or (self.amount_total or 0.0) <= 0:
            raise UserError(_(
                "Cannot mark quotation as Won: Total amount is ₹0.00!\n\n"
                "Please add at least one product with a valid price before marking this quote as Won."
            ))
        if not self.x_po_number:
            return {
                'type': 'ir.actions.act_window',
                'name': _('Enter Purchase Order'),
                'res_model': 'sale.order',
                'res_id': self.id,
                'view_mode': 'form',
                'view_id': self.env.ref('custom_crm_extended.view_sale_order_won_po_form').id,
                'target': 'new',
            }
        return self._confirm_won()

    def action_confirm_won(self):
        """Called from the PO popup form - validates PO number then confirms Won."""
        self.ensure_one()
        if not self.order_line or (self.amount_total or 0.0) <= 0:
            raise UserError(_(
                "Cannot mark quotation as Won: Total amount is â‚¹0.00!\n\n"
                "Please add at least one product with a valid price before marking this quote as Won."
            ))
        if not self.x_po_number:
            raise UserError(_('Please enter the PO Number before marking this quote as Won.'))
        self._confirm_won()
        return {'type': 'ir.actions.act_window_close'}

    def _confirm_won(self):
        """Internal: apply Won stage, lock quote, sync lead."""
        self.ensure_one()
        self.x_final_quote_locked = True
        self.x_quote_stage = 'won'
        self.x_lost_reason = False
        self.message_post(
            body=_('Quote marked as <b>Won</b>. PO: <b>%s</b>') % (self.x_po_number or '')
        )
        if self.opportunity_id:
            self.opportunity_id.action_move_to_won(
                po_number=self.x_po_number,
                po_date=self.x_po_date
            )

    def unlink(self):
        user = self.env.user
        if not user._is_admin() and not user.has_group('base.group_system'):
            if not self._user_can('perm_lead_unlink', False):
                raise UserError(_("Access Denied: You do not have permission to delete Quotations."))
        """If a Won quote is deleted, check linked lead and revert to Opportunity stage if no other Won quotes exist."""
        leads_to_revert = self.env['crm.lead']
        for order in self:
            if order.x_quote_stage == 'won' and order.opportunity_id:
                # Find if there are any OTHER won quotes for this lead that are NOT being deleted now
                other_won_quotes = self.env['sale.order'].search([
                    ('opportunity_id', '=', order.opportunity_id.id),
                    ('x_quote_stage', '=', 'won'),
                    ('id', 'not in', self.ids),
                ], limit=1)
                if not other_won_quotes:
                    leads_to_revert |= order.opportunity_id

        res = super(SaleOrder, self).unlink()

        for lead in leads_to_revert.exists():
            lead.action_move_to_opportunity_sync()

        return res

    def action_open_duplicate_wizard(self):
        """Opens wizard to duplicate quotation & lead with customer selection."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Duplicate Quotation'),
            'res_model': 'sale.order.duplicate.wizard',
            'view_mode': 'form',
            'view_id': self.env.ref('custom_crm_extended.view_sale_order_duplicate_wizard_form').id,
            'target': 'new',
            'context': {
                'default_order_id': self.id,
                'default_partner_id': self.partner_id.id,
                'default_contact_person_id': self.x_contact_person_id.id if self.x_contact_person_id else False,
                'default_user_id': self.user_id.id or self.env.uid,
            }
        }

    def action_mark_lost(self):
        """Mark quote as Lost - requires a lost reason."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Mark as Lost'),
            'res_model': 'sale.order',
            'res_id': self.id,
            'view_mode': 'form',
            'view_id': self.env.ref('custom_crm_extended.view_sale_order_lost_reason_form').id,
            'target': 'new',
        }

    def action_confirm_lost(self):
        """Confirm marking as Lost after reason is selected."""
        self.ensure_one()
        if not self.x_lost_reason:
            raise UserError(_('Please select a Lost Reason.'))
        self.x_quote_stage = 'lost'
        self.message_post(
            body=_('Quote marked as <b>Lost</b>. Reason: %s') % (
                dict(self._fields['x_lost_reason'].selection).get(self.x_lost_reason, '')
            )
        )
        return {'type': 'ir.actions.act_window_close'}

    def action_handoff_to_service(self):
        """Mark as handed off to service team."""
        self.ensure_one()
        if not self.x_assigned_to_service:
            raise UserError(_('Please select a Service team member before handoff.'))
        self.x_handoff_date = fields.Date.today()
        self.message_post(
            body=_('Handed off to service: <b>%s</b>. Remarks: %s') % (
                self.x_assigned_to_service.name,
                self.x_service_remarks or 'â€”'
            )
        )
        # Schedule an activity for the service person
        self.activity_schedule(
            'mail.mail_activity_data_todo',
            user_id=self.x_assigned_to_service.id,
            note=_('New order handed off for service delivery. Order: %s') % self.name,
        )


class SaleOrderLine(models.Model):
    """
    Extends sale.order.line.

    Existing fields used:
        product_id          - Product
        product_uom_qty     - Quantity
        product_uom         - Unit of Measure
        price_unit          - Unit Price
        discount            - % Discount per line (requires sale.group_discount_per_so_line)
        tax_id              - Taxes (GST, etc.) Many2many
        price_subtotal      - Subtotal (computed, no tax)
        price_total         - Total (computed, with tax)
        name                - Description
    """
    _inherit = 'sale.order.line'

    x_category_id = fields.Many2one('product.category', string='Category')
    x_sub_category_id = fields.Many2one('product.category', string='Sub Category')
    x_product_code = fields.Char(string='Product ID')
    x_product_name = fields.Char(
        string='Product Name',
        compute='_compute_x_product_name',
        store=True,
        readonly=False,
    )

    @api.depends('product_id')
    def _compute_x_product_name(self):
        for line in self:
            if line.product_id:
                line.x_product_name = line.product_id.product_tmpl_id.with_context(lang='en_US').name or ''
            elif not line.x_product_name:
                line.x_product_name = ''
    x_product_name_m2o = fields.Many2one(
        'product.product',
        string='Product Name',
        store=True,
        ondelete='set null',
    )
    x_hsn_code = fields.Char(
        string='HSN/SAC',
        compute='_compute_x_hsn_code',
        store=True,
        readonly=False,
    )

    @api.depends('product_id', 'product_id.l10n_in_hsn_code')
    def _compute_x_hsn_code(self):
        for line in self:
            if line.product_id:
                line.x_hsn_code = line.product_id.l10n_in_hsn_code or line.product_id.product_tmpl_id.l10n_in_hsn_code or ''
            elif not line.x_hsn_code:
                line.x_hsn_code = ''

    x_make = fields.Char(string='Make / Brand')
    x_default_price = fields.Float(string='Master Price', digits='Product Price')
    x_notes = fields.Char(string='Notes')
    x_technical_specs = fields.Text(string='Technical Specifications')
    x_section_image_urls = fields.Char(
        string='Section Image URLs',
        compute='_compute_x_section_image_urls',
        store=False,
    )

    @api.depends('display_type', 'order_id.order_line.product_id', 'order_id.order_line.sequence')
    def _compute_x_section_image_urls(self):
        import json, re
        for line in self:
            urls = []
            if line.display_type == 'line_section' and line.order_id:
                ordered = line.order_id.order_line.sorted(key=lambda l: (l.sequence, l.id or 0))
                prev_prod = False
                for l in ordered:
                    if l == line:
                        break
                    if not l.display_type and l.product_id:
                        prev_prod = l.product_id
                if prev_prod:
                    raw = prev_prod.description or prev_prod.product_tmpl_id.description or ''
                    urls = re.findall(r'<img[^>]+src="([^"]+)"', str(raw), flags=re.IGNORECASE)
            line.x_section_image_urls = json.dumps(urls) if urls else '[]'

    x_product_image = fields.Binary(
        string='Product Image',
        compute='_compute_x_product_image',
        store=True,
        readonly=False,
    )

    def _extract_internal_note_image(self, product):
        """Extract first embedded image attachment base64 from product Internal Notes."""
        import re
        raw = (product.description or product.product_tmpl_id.description or '') if product else ''
        if not raw:
            return False
        m = re.search(r'data-attachment-id="(\d+)"', str(raw)) or re.search(r'/web/image/(\d+)', str(raw))
        if m:
            att = self.env['ir.attachment'].sudo().browse(int(m.group(1))).with_context(bin_size=False)
            if att.exists() and att.datas:
                return att.datas
        return False

    @api.depends('product_id', 'product_id.image_128', 'product_id.product_tmpl_id.image_128', 'product_id.description', 'product_id.product_tmpl_id.description')
    def _compute_x_product_image(self):
        for line in self:
            if line.product_id:
                line.x_product_image = (
                    line.product_id.image_128
                    or line.product_id.image_1920
                    or line.product_id.product_tmpl_id.image_128
                    or line.product_id.product_tmpl_id.image_1920
                    or line._extract_internal_note_image(line.product_id)
                    or False
                )
            elif not line.x_product_image:
                line.x_product_image = False
    x_product_image_name = fields.Char(string='Product Image Name')

    # Toggle to show/hide Cost/Profit/Margin columns (admin only)
    x_show_cost_profit = fields.Boolean(
        string='Show Cost / Profit',
        default=False,
        help='Toggle to show or hide Cost, Profit and Margin columns. Admin only.',
    )

    # Cost field - visible to admin only (groups restriction in view)
    x_cost = fields.Float(
        string='Cost',
        digits='Product Price',
        default=0.0,
        help='Internal cost price. Not shown in quotation PDF.',
    )

    x_profit = fields.Float(
        string='Profit',
        compute='_compute_profit',
        digits='Product Price',
        store=True,
        help='Selling price minus cost price.',
    )

    x_profit_pct = fields.Float(
        string='Margin %',
        compute='_compute_profit',
        digits=(5, 2),
        store=True,
        help='Profit as percentage of selling price.',
    )

    @api.depends('price_unit', 'x_cost', 'product_uom_qty', 'discount')
    def _compute_profit(self):
        for line in self:
            sell = line.price_unit * (1 - (line.discount or 0) / 100) * (line.product_uom_qty or 1)
            cost = (line.x_cost or 0) * (line.product_uom_qty or 1)
            line.x_profit = sell - cost
            line.x_profit_pct = (line.x_profit / sell * 100) if sell else 0.0

    # ------------------------------------------------------------------
    # Flat discount per line (in addition to % discount)
    # ------------------------------------------------------------------
    x_flat_discount_line = fields.Float(
        string='Flat Disc.',
        default=0.0,
        digits='Product Price',
        help='Fixed amount discount on this line.',
    )

    x_price_after_flat_disc = fields.Float(
        string='Net Unit Price',
        compute='_compute_net_price',
        store=True,
        digits='Product Price',
        help='Unit price after applying flat line discount.',
    )

    # ------------------------------------------------------------------
    # GST visibility helper  (read from parent order toggle)
    # ------------------------------------------------------------------
    x_show_gst = fields.Boolean(
        string='Show GST',
        related='order_id.x_gst_included',
        store=False,
    )


    @api.onchange('product_id')
    def _onchange_product_id_apply_discount(self):
        """Apply order-level discount when product is selected."""

        # Clear taxes if GST is OFF
        if self.product_id and not self.order_id.x_gst_included:
            self.tax_ids = [(5, 0, 0)]

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for line in records:
            if not line.display_type:

                # Clear taxes if GST OFF
                if not line.order_id.x_gst_included:
                    line.write({'tax_ids': [(5, 0, 0)]})
        return records

    def _fill_custom_product_fields(self, product):
        categ = product.categ_id
        self.x_category_id = categ.parent_id if categ and categ.parent_id else categ
        self.x_sub_category_id = categ if categ and categ.parent_id else False
        self.x_product_code = product.default_code or ''
        self.x_product_name = product.product_tmpl_id.with_context(lang='en_US').name or product.with_context(lang='en_US').name or ''
        self.x_hsn_code = product.l10n_in_hsn_code or product.product_tmpl_id.l10n_in_hsn_code or ''
        self.x_make = product.x_make or product.product_tmpl_id.x_make or ''
        self.x_default_price = product.list_price or 0.0
        self.x_product_image = product.image_128 or product.image_1920 or product.product_tmpl_id.image_128 or product.product_tmpl_id.image_1920 or self._extract_internal_note_image(product) or False

    @api.onchange('product_id')
    def _onchange_custom_product_fields(self):
        if self.product_id:
            self._fill_custom_product_fields(self.product_id)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            product_id = vals.get('product_id')
            if product_id:
                product = self.env['product.product'].browse(product_id)
                categ = product.categ_id
                if not vals.get('x_category_id'):
                    vals['x_category_id'] = categ.parent_id.id if categ and categ.parent_id else categ.id if categ else False
                if not vals.get('x_sub_category_id'):
                    vals['x_sub_category_id'] = categ.id if categ and categ.parent_id else False
                if not vals.get('x_product_code'):
                    vals['x_product_code'] = product.default_code or ''
                if not vals.get('x_product_name'):
                    vals['x_product_name'] = product.with_context(lang='en_US').name or ''
                if not vals.get('x_product_name_m2o'):
                    vals['x_product_name_m2o'] = product_id
                if not vals.get('x_hsn_code'):
                    vals['x_hsn_code'] = product.l10n_in_hsn_code or product.product_tmpl_id.l10n_in_hsn_code or ''
                if not vals.get('x_make'):
                    vals['x_make'] = product.x_make or product.product_tmpl_id.x_make or ''
                if not vals.get('x_default_price'):
                    vals['x_default_price'] = product.list_price or 0.0
                if not vals.get('x_product_image'):
                    vals['x_product_image'] = product.image_128 or product.image_1920 or product.product_tmpl_id.image_128 or product.product_tmpl_id.image_1920 or False
        records = super().create(vals_list)
        if not self.env.context.get('skip_auto_section'):
            for line in records:
                if not line.display_type and line.product_id and line.order_id:
                    note_text = SaleOrderAutoSection._extract_product_internal_notes(line.product_id)
                    if note_text:
                        ordered = line.order_id.order_line.sorted(key=lambda l: (l.sequence, l.id or 0))
                        idx = list(ordered).index(line) if line in ordered else -1
                        next_line = ordered[idx + 1] if 0 <= idx and idx + 1 < len(ordered) else None
                        if not next_line or next_line.display_type != 'line_section':
                            self.with_context(skip_auto_section=True).create({
                                'order_id': line.order_id.id,
                                'display_type': 'line_section',
                                'name': note_text,
                                'sequence': (line.sequence or 10) + 1,
                            })
        return records

    # ==================================================================
    # COMPUTE
    # ==================================================================

    @api.depends('price_unit', 'x_flat_discount_line', 'product_uom_qty')
    def _compute_net_price(self):
        for line in self:
            if line.product_uom_qty:
                per_unit_flat = line.x_flat_discount_line / line.product_uom_qty
            else:
                per_unit_flat = 0.0
            line.x_price_after_flat_disc = max(0.0, line.price_unit - per_unit_flat)

    # ==================================================================
    # OVERRIDE price_subtotal to factor in flat line discount
    # ==================================================================
    # NOTE: We do NOT override _compute_amount because Odoo's tax engine
    # uses price_unit * (1 - discount/100) internally. Instead, we use
    # x_flat_discount_line as a display/info field and the salesperson
    # adjusts price_unit manually if they want it reflected in totals,
    # OR the client confirms they want a computed override (Phase 2).
    # This keeps the module safe and non-breaking for the tax engine.


class SaleOrderLineExtended(models.Model):
    _inherit = 'sale.order.line'

    @api.onchange('x_product_name_m2o')
    def _onchange_product_name_m2o(self):
        if self.x_product_name_m2o:
            self.product_id = self.x_product_name_m2o
            self._fill_custom_product_fields(self.x_product_name_m2o)

    @api.onchange('product_id')
    def _onchange_product_internal_note(self):
        """Sync product name m2o and GST toggle when product_id changes."""
        if self.product_id:
            self.x_product_name_m2o = self.product_id
            # Keep line taxes consistent with the order's own GST toggle,
            # regardless of the product's own default tax configuration.
            if self.order_id and not self.order_id.x_gst_included:
                self.tax_ids = [(5, 0, 0)]


class SaleOrderAutoSection(models.Model):
    _inherit = 'sale.order'

    x_assign_to_id = fields.Many2one('res.users', string='Assign To', tracking=True)

    @staticmethod
    def _extract_product_internal_notes(product):
        """Convert product.description (Internal Notes) HTML into clean multi-line text with bullets, preserving tables."""
        import re
        from html import unescape
        raw = product.description or product.product_tmpl_id.description or ''
        if not raw:
            return ''
        text = str(raw)
        # Remove uploaded file-box links (e.g. QR.png) so filenames don't leak as text
        text = re.sub(r'<div[^>]*class="[^"]*o_file_box[^"]*"[^>]*>.*?</div>', '', text, flags=re.IGNORECASE | re.DOTALL)
        text = re.sub(r'<a[^>]*class="[^"]*o_file_box[^"]*"[^>]*>.*?</a>', '', text, flags=re.IGNORECASE | re.DOTALL)

        # Preserve any HTML table(s) so they don't get flattened into plain text
        tables = re.findall(r'<table[^>]*>.*?</table>', text, flags=re.IGNORECASE | re.DOTALL)
        for idx, tbl in enumerate(tables):
            text = text.replace(tbl, f'__TABLE_PLACEHOLDER_{idx}__')

        # Convert ordered lists (<ol><li>...</li></ol>) to numbered lines
        def _ol_repl(match):
            items = re.findall(r'<li[^>]*>(.*?)</li>', match.group(0), flags=re.IGNORECASE | re.DOTALL)
            return '\n'.join(f"{i + 1}. {item.strip()}" for i, item in enumerate(items)) + '\n'

        text = re.sub(r'<ol[^>]*>.*?</ol>', _ol_repl, text, flags=re.IGNORECASE | re.DOTALL)
        # Convert unordered list items (<li>) to bullet lines
        text = re.sub(r'<li[^>]*>', '• ', text, flags=re.IGNORECASE)
        text = re.sub(r'</li>', '\n', text, flags=re.IGNORECASE)
        text = re.sub(r'<br\s*/?>', '\n', text, flags=re.IGNORECASE)
        text = re.sub(r'</(p|div|tr|h[1-6])>', '\n', text, flags=re.IGNORECASE)
        text = re.sub(r'<[^>]+>', '', text)
        text = unescape(text)
        lines = [ln.rstrip() for ln in text.splitlines() if ln.strip()]
        result_text = '\n'.join(lines).strip()

        # Reinsert preserved tables (cleaned of inner newlines so pre-wrap doesn't add blank lines)
        for idx, tbl in enumerate(tables):
            tbl_clean = re.sub(r'>\s+<', '><', tbl.strip())
            tbl_clean = re.sub(r'[\r\n]+', '', tbl_clean)
            placeholder = f'__TABLE_PLACEHOLDER_{idx}__'
            if placeholder in result_text:
                result_text = result_text.replace(placeholder, f'\n{tbl_clean}\n')
            else:
                result_text = (result_text + f'\n{tbl_clean}').strip() if result_text else tbl_clean

        return result_text.strip()

    @api.onchange('order_line')
    def _onchange_order_line_auto_section(self):
        """Auto-insert an editable multi-line section below newly added/changed product lines."""
        lines = list(self.order_line)
        if not lines:
            return
        # Space existing line sequences (10, 30, 50...) so new sections fit right below (11, 31, 51...)
        for idx, line in enumerate(lines):
            line.sequence = (idx + 1) * 20 - 10
        new_secs = []
        for idx, line in enumerate(lines):
            if not line.display_type and line.product_id:
                # Only auto-insert when the product line is new or its product_id just changed
                is_new_or_changed = (not line._origin) or (line.product_id != line._origin.product_id)
                if not is_new_or_changed:
                    continue
                note_text = self._extract_product_internal_notes(line.product_id)
                if note_text:
                    next_line = lines[idx + 1] if idx + 1 < len(lines) else None
                    if not next_line or next_line.display_type != 'line_section':
                        new_secs.append({
                            'display_type': 'line_section',
                            'name': note_text,
                            'sequence': line.sequence + 1,
                        })
        for sec_vals in new_secs:
            self.order_line += self.env['sale.order.line'].new(sec_vals)


class SaleOrderSettings(models.Model):
    _inherit = 'sale.order'

    x_assign_to_id = fields.Many2one('res.users', string='Assign To', tracking=True)

    @api.model
    def _user_can(self, perm_name, default=False):
        user = self.env.user
        if user._is_admin() or user.has_group('base.group_system'):
            return True
        if user.custom_perm_override:
            val = getattr(user, perm_name, None)
            return bool(val if val is not None else default)
        if user.crm_job_id and hasattr(user.crm_job_id, perm_name):
            return bool(getattr(user.crm_job_id, perm_name))
        val = getattr(user, perm_name, None)
        return bool(val if val is not None else default)

    @api.model
    def get_views(self, views, options=None):
        res = super(SaleOrder, self).get_views(views, options=options)
        user = self.env.user
        if not user._is_admin() and not user.has_group('base.group_system'):
            can_create = self._user_can('perm_lead_create', True)
            can_write = self._user_can('perm_lead_write', True)
            can_delete = self._user_can('perm_lead_unlink', False)

            for vtype in ['form', 'list', 'tree', 'kanban']:
                if vtype in res.get('views', {}):
                    arch_str = res['views'][vtype].get('arch')
                    if arch_str:
                        doc = etree.fromstring(arch_str)
                        if not can_create:
                            doc.attrib['create'] = 'false'
                        if not can_write:
                            doc.attrib['edit'] = 'false'
                        if not can_delete:
                            doc.attrib['delete'] = 'false'
                        res['views'][vtype]['arch'] = etree.tostring(doc, encoding='unicode')
        return res

    @api.model
    def check_access_rights(self, operation, raise_exception=True):
        user = self.env.user
        if not user._is_admin() and not user.has_group('base.group_system'):
            if operation == 'create' and not self._user_can('perm_lead_create', True):
                if raise_exception:
                    raise UserError(_("Access Denied: You do not have permission to create Quotations."))
                return False
            if operation == 'write' and not self._user_can('perm_lead_write', True):
                if raise_exception:
                    raise UserError(_("Access Denied: You do not have permission to update Quotations."))
                return False
            if operation == 'unlink' and not self._user_can('perm_lead_unlink', False):
                if raise_exception:
                    raise UserError(_("Access Denied: You do not have permission to delete Quotations."))
                return False
        return super(SaleOrder, self).check_access_rights(operation, raise_exception=raise_exception)

    def action_go_dashboard(self):
        return {
            'type': 'ir.actions.act_url',
            'url': '/odoo/action-435',
            'target': 'self',
        }

    def action_open_settings(self):
        return {
            'type': 'ir.actions.act_url',
            'url': '/odoo/settings',
            'target': 'self',
        }


class ResPartnerContactName(models.Model):
    _inherit = 'res.partner'

    def _get_name(self):
        if self.env.context.get('no_display_parent'):
            return self.name or ''
        return super()._get_name()

    def name_get(self):
        if self.env.context.get('no_display_parent'):
            return [(p.id, p.name or '') for p in self]
        return super().name_get()



class IrSequenceActiveFix(models.Model):
    _inherit = 'ir.sequence'

    def read(self, fields=None, load='_classic_read'):
        return super(IrSequenceActiveFix, self.with_context(active_test=False)).read(fields=fields, load=load)

    def web_read(self, specification):
        return super(IrSequenceActiveFix, self.with_context(active_test=False)).web_read(specification)
