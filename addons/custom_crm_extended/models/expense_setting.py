# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class ExpenseSetting(models.Model):
    _name = 'expense.setting'
    _description = 'Voucher Management'

    name = fields.Char(string="Name", default="Voucher Management")

    # Authorized Expense Managers who can access this page alongside Admin
    authorized_manager_ids = fields.Many2many(
        'res.users',
        'expense_setting_authorized_users_rel',
        'setting_id',
        'user_id',
        string="Authorized Expense Managers",
        domain="[('share', '=', False)]",
        compute='_compute_authorized_managers',
        inverse='_inverse_authorized_managers',
        store=False,
        help="Selected users will have permission to view and manage Expense Settings alongside System Admins."
    )

    # Expense Configuration Fields
    new_expense_type_name = fields.Char(string="New Expense Type")
    new_expense_type_is_km = fields.Boolean(string="KM Based ?", default=False)
    new_expense_type_km_rate = fields.Float(string="Rate per KM (₹)", default=0.0)
    new_expense_type_budget_limit = fields.Float(string="Limit Amount (₹)", default=0.0)
    new_expense_type_calculation_type = fields.Selection([
        ('daily', 'Per Day'),
        ('fixed', 'Fixed (Per Visit)'),
    ], string="Calculation Type", default='daily')
    new_expense_type_job_ids = fields.Many2many(
        'hr.job',
        'expense_setting_new_type_job_rel',
        'setting_id',
        'job_id',
        string="Allowed Job Positions",
        help="Select one or multiple job positions. Leave empty for all."
    )
    
    expense_type_ids = fields.Many2many(
        'service.ticket.expense.type',
        string="Expense Types",
        compute='_compute_expense_type_ids',
        readonly=False
    )

    show_department_table = fields.Boolean(
        string="Show Departments",
        default=True,
        help="Toggle to expand or shrink the Department Approver table."
    )

    has_active_department_approvers = fields.Boolean(
        string="Has Active Approvers",
        compute='_compute_has_active_department_approvers',
        store=False,
        help="Indicates whether any department currently has an active voucher approver."
    )

    department_ids = fields.Many2many(
        'hr.department',
        string="Departments",
        compute='_compute_department_ids',
        inverse='_inverse_department_ids',
        readonly=False
    )

    def _compute_department_ids(self):
        depts = self.env['hr.department'].search([])
        for rec in self:
            rec.department_ids = depts

    def _inverse_department_ids(self):
        pass

    @api.depends('department_ids.voucher_manager_id', 'department_ids.voucher_approval_active')
    def _compute_has_active_department_approvers(self):
        for rec in self:
            has_active = any(bool(d.voucher_approval_active and d.voucher_manager_id) for d in rec.department_ids)
            rec.has_active_department_approvers = has_active
            if has_active:
                rec.show_department_table = True

    def write(self, vals):
        if 'department_ids' in vals:
            for cmd in vals['department_ids']:
                if isinstance(cmd, (list, tuple)) and len(cmd) == 3 and cmd[0] == 1:
                    dept_id = cmd[1]
                    dept_vals = cmd[2]
                    if dept_vals:
                        dept = self.env['hr.department'].browse(dept_id)
                        dept.write(dept_vals)
                        dept._sync_voucher_approver_to_members()
        if 'show_department_table' in vals and not vals['show_department_table']:
            for rec in self:
                if rec.has_active_department_approvers:
                    vals['show_department_table'] = True
                    break
        return super().write(vals)

    def _compute_authorized_managers(self):
        all_cos = self.env['res.company'].sudo().search([])
        for rec in self:
            rec.authorized_manager_ids = all_cos.mapped('crm_authorized_expense_manager_ids')

    def _inverse_authorized_managers(self):
        all_cos = self.env['res.company'].sudo().search([])
        for rec in self:
            old_mgr_ids = set(all_cos.mapped('crm_authorized_expense_manager_ids').ids)
            new_mgr_ids = set(rec.authorized_manager_ids.ids)
            added_ids = new_mgr_ids - old_mgr_ids
            removed_ids = old_mgr_ids - new_mgr_ids
            all_cos.sudo().write({
                'crm_authorized_expense_manager_ids': [(6, 0, rec.authorized_manager_ids.ids)]
            })
            for d in self.env['hr.department'].sudo().search([]):
                d._sync_voucher_approver_to_members()

            # Direct sync: ensure all member profiles reflect the active Global Manager
            primary_global_mgr = rec.authorized_manager_ids.filtered(lambda u: u.id not in (1, 2))[:1]
            if primary_global_mgr:
                for emp_user in self.env['res.users'].sudo().search([('share', '=', False), ('active', '=', True), ('id', 'not in', [1, 2])]):
                    dept = emp_user.crm_department_id or (emp_user.employee_id and emp_user.employee_id.department_id)
                    if not dept or not dept.voucher_approval_active or not dept.voucher_manager_id:
                        if emp_user.crm_expense_manager_id != primary_global_mgr and emp_user.id != primary_global_mgr.id:
                            emp_user.with_context(skip_sync=True).sudo().write({'crm_expense_manager_id': primary_global_mgr.id})

            # Send Notification to newly appointed Global Voucher Managers & Assigner
            assigner = self.env.user
            for uid in added_ids:
                u = self.env['res.users'].browse(uid)
                if u.exists() and u.id != 1:
                    try:
                        # 1. Appointed User Side
                        self.env['crm.notification'].create_notification(
                            user=u,
                            title='Global Voucher Manager Assigned',
                            summary=f"You have been designated as a Global Authorized Voucher Manager for {company.name} by {assigner.name}. You now have full approval authority over company expense vouchers.",
                            category='voucher',
                            sender=assigner,
                            res_model='expense.setting',
                            res_id=rec.id,
                            record_ref_name='Expense Settings',
                        )
                        # 2. Assigner Side (Who appointed)
                        if assigner.id != u.id and assigner.id != 1:
                            self.env['crm.notification'].create_notification(
                                user=assigner,
                                title='Manager Assignment Confirmed',
                                summary=f"You have successfully appointed {u.name} as a Global Authorized Voucher Manager for {company.name}.",
                                category='voucher',
                                sender=assigner,
                                res_model='expense.setting',
                                res_id=rec.id,
                                record_ref_name='Expense Settings',
                            )
                    except Exception:
                        pass

            # Send Notification for Revoked Global Voucher Managers
            for uid in removed_ids:
                u = self.env['res.users'].browse(uid)
                if u.exists() and u.id != 1:
                    try:
                        # 1. Revoked User Side
                        self.env['crm.notification'].create_notification(
                            user=u,
                            title='Global Voucher Manager Revoked',
                            summary=f"Your role as Global Authorized Voucher Manager for {company.name} has been revoked by {assigner.name}.",
                            category='voucher',
                            sender=assigner,
                            res_model='expense.setting',
                            res_id=rec.id,
                            record_ref_name='Expense Settings',
                        )
                        # 2. Assigner Side (Who revoked)
                        if assigner.id != u.id and assigner.id != 1:
                            self.env['crm.notification'].create_notification(
                                user=assigner,
                                title='Manager Role Revoked',
                                summary=f"You have revoked {u.name}'s role as Global Authorized Voucher Manager for {company.name}.",
                                category='voucher',
                                sender=assigner,
                                res_model='expense.setting',
                                res_id=rec.id,
                                record_ref_name='Expense Settings',
                            )
                    except Exception:
                        pass
        return

    def _unused_dummy(self):
        company = self.env.company
        for rec in self:
            company.sudo().write({
                'crm_authorized_expense_manager_ids': [(6, 0, rec.authorized_manager_ids.ids)]
            })

    @api.model
    def check_access_rights(self, operation, raise_exception=True):
        user = self.env.user
        if user._is_admin() or user.has_group('base.group_system'):
            return super().check_access_rights(operation, raise_exception=raise_exception)
        
        # Check if user is in authorized_manager_ids
        company = self.env.company
        authorized_ids = company.sudo().crm_authorized_expense_manager_ids.ids
        if user.id in authorized_ids:
            return super().check_access_rights(operation, raise_exception=raise_exception)

        return super().check_access_rights(operation, raise_exception=raise_exception)
        if False and raise_exception:
            raise ValidationError(_("Access Denied: Only System Administrators and Authorized Expense Managers can view or modify Expense Settings."))
        return False

    @api.model
    def user_has_expense_settings_access(self, user_id=None):
        """Helper called by dashboard to check if logged-in user or preview user has permission."""
        uid = int(user_id) if user_id else self.env.user.id
        user = self.env["res.users"].browse(uid).sudo()
        if not user.exists():
            user = self.env.user.sudo()
        if user._is_admin() or user.has_group("base.group_system"):
            return True
        all_companies = self.env["res.company"].sudo().search([])
        authorized_ids = all_companies.mapped("crm_authorized_expense_manager_ids").ids
        if user.id in authorized_ids:
            return True
        return bool(self.env["hr.department"].sudo().search([
            ("voucher_approval_active", "=", True),
            "|",
            ("voucher_manager_id", "=", user.id),
            ("manager_user_id", "=", user.id),
        ], limit=1))

    @api.model
    def check_manager_changes(self, auth_manager_ids=None, departments=None):
        """Computes differences in Global Authorized Managers and Department Approvers

        returns: {
            'has_changes': bool,
            'appointments': list of dicts,
            'revocations': list of dicts
        }
        """
        company = self.env.company
        current_global_ids = set(company.crm_authorized_expense_manager_ids.ids)
        new_global_ids = set(int(x) for x in auth_manager_ids) if auth_manager_ids is not None else current_global_ids

        added_global_ids = new_global_ids - current_global_ids
        removed_global_ids = current_global_ids - new_global_ids

        appointments = []
        revocations = []

        # 1. Global Voucher Managers
        for uid in added_global_ids:
            u = self.env['res.users'].browse(uid)
            if u.exists():
                appointments.append({
                    'badge': 'Global Manager',
                    'name': u.name,
                    'action': 'Appointed',
                })

        for uid in removed_global_ids:
            u = self.env['res.users'].browse(uid)
            if u.exists():
                revocations.append({
                    'badge': 'Global Manager',
                    'name': u.name,
                    'action': 'Revoked',
                })

        # 2. Department Voucher Approvers & Toggle Activity
        if departments and isinstance(departments, list):
            for d in departments:
                dept_id = d.get('id')
                if not dept_id:
                    continue
                dept = self.env['hr.department'].browse(dept_id)
                if not dept.exists():
                    continue

                old_active = bool(dept.voucher_approval_active)
                old_app_id = dept.voucher_manager_id.id if dept.voucher_manager_id else False
                new_active = bool(d.get('voucher_approval_active'))
                
                raw_new_app = d.get('voucher_manager_id')
                if isinstance(raw_new_app, (list, tuple)) and raw_new_app:
                    new_app_id = raw_new_app[0]
                elif raw_new_app:
                    new_app_id = int(raw_new_app)
                else:
                    new_app_id = False

                # Case A: Toggle was ON, now turned OFF (Revoked / Deactivated)
                if old_active and not new_active:
                    name = dept.voucher_manager_id.name if dept.voucher_manager_id else dept.name
                    revocations.append({
                        'badge': f"{dept.name} Dept",
                        'name': name,
                        'action': 'Deactivated (Toggle OFF)',
                    })

                # Case B: Toggle was OFF, now turned ON (Appointed / Activated)
                elif not old_active and new_active:
                    new_u = self.env['res.users'].browse(new_app_id) if new_app_id else False
                    name = new_u.name if new_u else dept.name
                    appointments.append({
                        'badge': f"{dept.name} Dept",
                        'name': name,
                        'action': 'Activated (Toggle ON)',
                    })

                # Case C: Toggle stays ON, but Approver changed
                elif old_active and new_active and old_app_id != new_app_id:
                    if old_app_id:
                        old_u = self.env['res.users'].browse(old_app_id)
                        revocations.append({
                            'badge': f"{dept.name} Dept",
                            'name': old_u.name,
                            'action': 'Revoked',
                        })
                    if new_app_id:
                        new_u = self.env['res.users'].browse(new_app_id)
                        appointments.append({
                            'badge': f"{dept.name} Dept",
                            'name': new_u.name,
                            'action': 'Appointed',
                        })

        return {
            'has_changes': bool(appointments or revocations),
            'appointments': appointments,
            'revocations': revocations,
        }

    def _compute_expense_type_ids(self):
        all_types = self.env['service.ticket.expense.type'].search([])
        for rec in self:
            rec.expense_type_ids = all_types

    def action_add_expense_type(self):
        self.ensure_one()
        if self.new_expense_type_name:
            name = self.new_expense_type_name.strip()
            if name:
                self.env['service.ticket.expense.type'].create({
                    'name': name,
                    'is_km_based': bool(self.new_expense_type_is_km),
                    'km_rate': self.new_expense_type_km_rate or 0.0,
                    'budget_limit': self.new_expense_type_budget_limit or 0.0,
                    'calculation_type': 'km' if self.new_expense_type_is_km else (self.new_expense_type_calculation_type or 'daily'),
                    'budget_cycle': 'per_ticket',
                    'job_ids': [(6, 0, self.new_expense_type_job_ids.ids)] if self.new_expense_type_job_ids else False,
                    'active': True,
                })
            self.new_expense_type_name = False
            self.new_expense_type_is_km = False
            self.new_expense_type_km_rate = 0.0
            self.new_expense_type_budget_limit = 0.0
            self.new_expense_type_job_ids = [(5, 0, 0)]
        return {
            'type': 'ir.actions.client',
            'tag': 'reload',
        }

    def action_back_to_submissions(self):
        self.ensure_one()
        return {
            'name': _('Voucher Submissions'),
            'type': 'ir.actions.act_window',
            'res_model': 'service.ticket.voucher.line',
            'view_mode': 'list,form',
            'context': {'search_default_filter_submitted': 1},
            'target': 'current',
        }


class IrSequence(models.Model):
    _inherit = 'ir.sequence'

    equipment_sequence_type = fields.Selection([
        ('equipment_id', 'Equipment ID'),
        ('serial_number', 'Equipment Serial Number'),
    ], string='Name', compute='_compute_equipment_sequence_type', inverse='_inverse_equipment_sequence_type', store=True, readonly=False)

    # Equipment Category linkage for Category-wise Equipment IDs
    equipment_category_id = fields.Many2one(
        'product.category', 
        string="Category", 
        ondelete='set null', 
        help="Assign this Equipment ID sequence to a specific category. Leave blank for default."
    )

    # Link Serial Number to Equipment ID
    linked_equipment_id_seq_id = fields.Many2one(
        'ir.sequence',
        string="Linked Equipment ID Series",
        domain="[('code', '=', 'crm.equipment.id')]",
        ondelete='set null',
        help="Select which Equipment ID series this Serial Number series belongs to."
    )

    voucher_sequence_type = fields.Selection([
        ('ticket', 'Ticket Voucher'),
        ('general', 'General Voucher'),
        ('both', 'Both (Shared)'),
    ], string='Voucher Type', compute='_compute_voucher_sequence_type', inverse='_inverse_voucher_sequence_type', store=True, readonly=False)

    @api.depends('name', 'prefix', 'equipment_category_id')
    def _compute_display_name(self):
        for rec in self:
            if rec.code in ('crm.equipment.id', 'crm.equipment.serial'):
                prefix_info = f" [Prefix: {rec.prefix}]" if rec.prefix else ""
                cat_info = f" ({rec.equipment_category_id.name})" if rec.equipment_category_id else ""
                rec.display_name = f"{rec.name or 'Sequence'}{prefix_info}{cat_info}"
            else:
                super(IrSequence, rec)._compute_display_name()

    @api.depends('code')
    def _compute_equipment_sequence_type(self):
        for rec in self:
            if rec.code == 'crm.equipment.id':
                rec.equipment_sequence_type = 'equipment_id'
            elif rec.code == 'crm.equipment.serial':
                rec.equipment_sequence_type = 'serial_number'
            else:
                rec.equipment_sequence_type = False

    def _inverse_equipment_sequence_type(self):
        for rec in self:
            if rec.equipment_sequence_type == 'equipment_id':
                rec.code = 'crm.equipment.id'
            elif rec.equipment_sequence_type == 'serial_number':
                rec.code = 'crm.equipment.serial'

    @api.onchange('equipment_sequence_type')
    def _onchange_equipment_sequence_type(self):
        if self.equipment_sequence_type == 'equipment_id':
            self.code = 'crm.equipment.id'
            self.name = 'Equipment ID'
        elif self.equipment_sequence_type == 'serial_number':
            self.code = 'crm.equipment.serial'
            self.name = 'Equipment Serial Number'
            self.equipment_category_id = False

    @api.depends('code')
    def _compute_voucher_sequence_type(self):
        code_map = {
            'service.ticket.voucher.seq': 'ticket',
            'general.voucher.seq': 'general',
            'shared.voucher.seq': 'both',
        }
        for rec in self:
            rec.voucher_sequence_type = code_map.get(rec.code, False)

    def _inverse_voucher_sequence_type(self):
        type_map = {
            'ticket': 'service.ticket.voucher.seq',
            'general': 'general.voucher.seq',
            'both': 'shared.voucher.seq',
        }
        for rec in self:
            if rec.voucher_sequence_type in type_map:
                rec.code = type_map[rec.voucher_sequence_type]

    @api.onchange('voucher_sequence_type')
    def _onchange_voucher_sequence_type(self):
        type_map = {
            'ticket': ('service.ticket.voucher.seq', 'Ticket Voucher'),
            'general': ('general.voucher.seq', 'General Voucher'),
            'both': ('shared.voucher.seq', 'Voucher (Shared)'),
        }
        if self.voucher_sequence_type in type_map:
            code, default_name = type_map[self.voucher_sequence_type]
            self.code = code
            if not self.name:
                self.name = default_name

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            # Force company_id = False for All Companies
            if vals.get('code') in ('crm.equipment.id', 'crm.equipment.serial', 'service.ticket', 'service.ticket.voucher.seq', 'general.voucher.seq', 'shared.voucher.seq'):
                vals['company_id'] = False

            if vals.get('equipment_sequence_type') == 'equipment_id':
                vals['code'] = 'crm.equipment.id'
                vals['name'] = 'Equipment ID'
            elif vals.get('equipment_sequence_type') == 'serial_number':
                vals['code'] = 'crm.equipment.serial'
                vals['name'] = 'Equipment Serial Number'
                vals['equipment_category_id'] = False
        return super().create(vals_list)

    def write(self, vals):
        for record in self:
            code = vals.get('code', record.code)
            if code in ('crm.equipment.id', 'crm.equipment.serial', 'service.ticket', 'service.ticket.voucher.seq', 'general.voucher.seq', 'shared.voucher.seq'):
                if 'company_id' in vals and vals['company_id']:
                    vals['company_id'] = False
        return super().write(vals)

    @api.constrains('code', 'prefix', 'equipment_category_id', 'active')
    def _check_unique_equipment_sequence(self):
        for rec in self:
            if rec.code == 'crm.equipment.id' and rec.active and rec.prefix:
                clean_prefix = (rec.prefix or '').strip()

                # 1. Unique prefix among ACTIVE series
                is_module_loading = bool(
                    self.env.context.get('install_mode')
                    or self.env.context.get('module')
                    or self.env.context.get('noupdate')
                )
                if clean_prefix:
                    dup_prefix = self.sudo().search([
                        ('id', '!=', rec.id),
                        ('code', '=', 'crm.equipment.id'),
                        ('active', '=', True),
                        ('prefix', '=', clean_prefix),
                    ], limit=1)
                    if dup_prefix and not is_module_loading:
                        raise ValidationError(_(
                            "An active Equipment Series with prefix '%s' already exists (Name: %s)! "
                            "\nPlease use a unique prefix or inactivate the existing one first."
                        ) % (clean_prefix, dup_prefix.display_name or dup_prefix.name))

                # 2. Only ONE ACTIVE General series (where Category is empty)
                if not rec.equipment_category_id:
                    dup_gen = self.sudo().search([
                        ('id', '!=', rec.id),
                        ('code', '=', 'crm.equipment.id'),
                        ('active', '=', True),
                        ('equipment_category_id', '=', False),
                    ], limit=1)
                    if dup_gen and not is_module_loading:
                        raise ValidationError(_(
                            "An active General Equipment Series already exists (Name: %s)! "
                            "\nOnly one General series can be active at a time. \nPlease inactivate the existing one before activating this one."
                        ) % (dup_gen.display_name or dup_gen.name))

                # 3. Only ONE ACTIVE series per Category
                if rec.equipment_category_id:
                    dup_cat = self.sudo().search([
                        ('id', '!=', rec.id),
                        ('code', '=', 'crm.equipment.id'),
                        ('active', '=', True),
                        ('equipment_category_id', '=', rec.equipment_category_id.id),
                    ], limit=1)
                    if dup_cat:
                        raise ValidationError(_(
                            "An active series already exists for category '%s'."
                            "Each category can have only one active series to keep numbering organized. Please turn off the existing one before activating this new series."
                        ) % (rec.equipment_category_id.name, dup_cat.display_name or dup_cat.name))

    @api.constrains('code', 'voucher_sequence_type', 'prefix', 'active', 'company_id', 'padding', 'number_increment', 'number_next')
    def _check_unique_voucher_sequence(self):
        voucher_codes = ('service.ticket.voucher.seq', 'general.voucher.seq', 'shared.voucher.seq')
        is_module_loading = bool(
            self.env.context.get('install_mode')
            or self.env.context.get('module')
            or self.env.context.get('noupdate')
        )
        for rec in self:
            if rec.code not in voucher_codes:
                continue

            if rec.padding <= 0 or rec.number_increment <= 0 or rec.number_next <= 0:
                raise ValidationError(_("Sequence Size, Step, and Next Number must be greater than 0."))

            if not rec.active or is_module_loading:
                continue

            company_domain = [('company_id', '=', rec.company_id.id if rec.company_id else False)]

            # 1. Only ONE active sequence per Voucher Type & Company
            dup_type = self.sudo().search([
                ('id', '!=', rec.id),
                ('code', '=', rec.code),
                ('active', '=', True),
            ] + company_domain, limit=1)
            if dup_type:
                raise ValidationError(_(
                    "An active sequence already exists for this Voucher Type (Name: %s). "
                    "Please deactivate the existing one before activating another."
                ) % (dup_type.name,))

            # 2. Shared vs Separate conflict check
            conflict_codes = ('service.ticket.voucher.seq', 'general.voucher.seq') if rec.code == 'shared.voucher.seq' else ('shared.voucher.seq',)
            dup_conflict = self.sudo().search([
                ('id', '!=', rec.id),
                ('code', 'in', conflict_codes),
                ('active', '=', True),
            ] + company_domain, limit=1)
            if dup_conflict:
                raise ValidationError(_(
                    "Cannot activate this sequence because '%s' is already active for the same company. "
                    "Use either 'Both (Shared)' OR separate 'Ticket Voucher' / 'General Voucher' sequences."
                ) % (dup_conflict.name,))

            # 3. Unique active prefix among voucher sequences (per Company)
            clean_prefix = (rec.prefix or '').strip()
            if clean_prefix:
                dup_prefix = self.sudo().search([
                    ('id', '!=', rec.id),
                    ('code', 'in', voucher_codes),
                    ('active', '=', True),
                    ('prefix', '=', clean_prefix),
                ] + company_domain, limit=1)
                if dup_prefix:
                    raise ValidationError(_(
                        "An active Voucher sequence with prefix '%s' already exists (Name: %s). "
                        "Please use a unique prefix."
                    ) % (clean_prefix, dup_prefix.name))

