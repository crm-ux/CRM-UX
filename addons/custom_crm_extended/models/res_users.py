from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError

class ResUsers(models.Model):
    _inherit = 'res.users'

    # Hierarchy & Organization dropdowns
    employee_id = fields.Many2one('hr.employee', string='Related Employee', compute='_compute_employee_id', readonly=True)
    crm_department_id = fields.Many2one('hr.department', string='Department')
    crm_job_id = fields.Many2one('hr.job', string='Job Position / Role')
    crm_manager_id = fields.Many2one('res.users', string='Reports To (Manager)', domain="[('share', '=', False)]")
    crm_expense_manager_id = fields.Many2one(
        'res.users',
        string='Voucher Approver',
        domain="[('share', '=', False)]",
        compute='_compute_crm_expense_manager_id',
        store=False,
    )

    @api.depends('crm_manager_id', 'crm_department_id', 'employee_id.department_id', 'crm_job_id', 'crm_voucher_department_ids')
    def _compute_crm_expense_manager_id(self):
        """Resolves the Voucher Approver strictly from Voucher Configuration."""
        for user in self:
            if user.id in (1, 2) or user.share:
                user.crm_expense_manager_id = False
                continue
            approver = False
            try:
                approver = self.env['service.ticket'].sudo()._get_voucher_approver_for_employee(user)
            except Exception:
                pass
            user.crm_expense_manager_id = approver if (approver and approver.id != user.id) else False
    is_manager_role = fields.Boolean(related='crm_job_id.is_manager_role', string='Is Manager Role', readonly=True)
    is_department_head = fields.Boolean(string='Is Department Head', compute='_compute_is_department_head')
    is_head_of_department = fields.Boolean(string='Is Head of Department', compute='_compute_is_head_of_department')
    manager_display_html = fields.Html(string='Manager Name', compute='_compute_manager_display_html', sanitize=False)

    def _compute_is_department_head(self):
        for user in self:
            if not user.id:
                user.is_department_head = False
                continue
            user.is_department_head = bool(self.env['hr.department'].sudo().search([
                ('manager_user_id', '=', user.id)
            ], limit=1))

    @api.depends('crm_department_id', 'crm_department_id.manager_user_id')
    def _compute_is_head_of_department(self):
        for user in self:
            if user.crm_department_id and user.crm_department_id.manager_user_id.id == user.id:
                user.is_head_of_department = True
            else:
                user.is_head_of_department = False

    @api.depends('name', 'login', 'crm_department_id', 'crm_department_id.manager_user_id')
    def _compute_manager_display_html(self):
        for user in self:
            name_str = user.name or user.login or ''
            is_head = bool(user.crm_department_id and user.crm_department_id.manager_user_id.id == user.id)
            if is_head:
                user.manager_display_html = f'''<div class="d-inline-flex align-items-center"><span class="fw-bold text-dark">{name_str}</span><span class="badge px-2 py-1 ms-2 badge-dept-head" style="font-size: 11px; font-weight: 600; background-color: #0b3d91 !important; color: #ffffff !important; border-radius: 4px;"><i class="fa fa-star text-warning me-1"></i>Department Head</span></div>'''
            else:
                user.manager_display_html = f'''<span class="text-dark">{name_str}</span>'''

    @api.constrains('crm_manager_id')
    def _check_crm_manager_recursion(self):
        """Prevents self-reporting and circular reporting loops."""
        for user in self:
            if not user.crm_manager_id:
                continue
            if user.crm_manager_id.id == user.id:
                raise ValidationError(_("An employee cannot be set as their own reporting manager."))
            curr = user.crm_manager_id
            visited = {user.id}
            while curr:
                if curr.id in visited:
                    raise ValidationError(_("Circular reporting detected: %s cannot report to %s as it creates an infinite reporting loop.") % (user.name, user.crm_manager_id.name))
                visited.add(curr.id)
                curr = curr.crm_manager_id
    crm_employee_tag_ids = fields.Many2many('hr.employee.category', string='Employee Tags')
    crm_subordinate_ids = fields.One2many('res.users', 'crm_manager_id', string='Direct Reports / Subordinates')
    crm_department_ids = fields.Many2many('hr.department', 'res_users_hr_department_rel', 'user_id', 'department_id', string='Managed Sub-Departments', compute='_compute_department_scope', store=True, readonly=False)
    crm_voucher_department_ids = fields.Many2many(
        'hr.department',
        'res_users_voucher_dept_rel',
        'user_id',
        'department_id',
        string='Voucher Approver for Departments',
        domain="[('id', '!=', crm_department_id)]",
        help='Departments this manager is designated to approve vouchers for.'
    )

    @api.depends('name', 'email', 'crm_department_id.name')
    def _compute_display_name(self):
        """Show clean user name by default, and rich format 'Name (Dept · Email)' when requested in context."""
        show_rich = self.env.context.get('show_rich_user_name')
        for user in self:
            name = user.name or ''
            if not show_rich:
                user.display_name = name
                continue
            emp = user.employee_id
            dept = (user.crm_department_id and user.crm_department_id.name) or (emp and emp.department_id and emp.department_id.name) or ''
            email = (user.partner_id and user.partner_id.email) or user.email or (emp and emp.work_email) or ''
            extra = []
            if dept:
                extra.append(dept)
            if email:
                extra.append(email)
            if extra:
                user.display_name = f"{name} ({' · '.join(extra)})"
            else:
                user.display_name = name

    def name_get(self):
        result = []
        for user in self:
            result.append((user.id, user.display_name or user.name or ''))
        return result


    @api.model
    def name_search(self, name='', domain=None, operator='ilike', limit=100):
        """Allow searching by name, email, or department."""
        dom = list(domain or [])
        if name:
            search_dom = ['|', '|',
                ('name', operator, name),
                ('email', operator, name),
                ('crm_department_id.name', operator, name)
            ]
            dom = search_dom + dom
        records = self.search(dom, limit=limit)
        if self.env.context.get('show_manager_bracket'):
            return [(r.id, f"{r.name or r.login} ({(r.crm_department_id and r.crm_department_id.name) or 'N/A'})") for r in records]
        return [(r.id, r.display_name or r.name or r.login) for r in records]

    @api.model
    def _name_search(self, name, domain=None, operator='ilike', limit=None, order=None):
        domain = list(domain or [])
        if name:
            domain = ['|', '|',
                ('name', operator, name),
                ('email', operator, name),
                ('crm_department_id.name', operator, name)
            ] + domain
        records = self.search(domain, limit=limit, order=order)
        if self.env.context.get('show_manager_bracket'):
            return [(r.id, f"{r.name or r.login} ({(r.crm_department_id and r.crm_department_id.name) or 'N/A'})") for r in records]
        return [(r.id, r.display_name or r.name or r.login) for r in records]




    @api.model
    def get_my_profile_data(self, user_id=None):
        uid = int(user_id) if user_id else self.env.user.id
        u = self.browse(uid).sudo()
        if not u.exists():
            u = self.env.user.sudo()
        partner = u.partner_id.sudo() if u.partner_id else False

        img = False
        if u.image_128:
            img = u.image_128.decode('ascii') if isinstance(u.image_128, bytes) else str(u.image_128)

        # Look up employee linked to this user
        emp = self.env['hr.employee'].sudo().search([('user_id', '=', u.id)], limit=1)
        if not emp and getattr(u, 'employee_id', False):
            emp = u.employee_id.sudo()

        phone_val = getattr(partner, 'phone', '') or getattr(u, 'phone', '') or (emp and getattr(emp, 'work_phone', '')) or ''
        mobile_val = (emp and getattr(emp, 'mobile_phone', '')) or getattr(partner, 'mobile', '') or getattr(u, 'mobile', '') or ''

        # Dynamically resolve live Voucher Approver directly from Voucher Configuration
        approver = False
        try:
            approver = self.env['service.ticket'].sudo()._get_voucher_approver_for_employee(u)
        except Exception:
            pass
        if not approver:
            all_cos = self.env['res.company'].sudo().search([])
            global_mgrs = all_cos.mapped('crm_authorized_expense_manager_ids').filtered(lambda x: x.active and x.id not in (1, 2) and x.id != u.id)
            approver = global_mgrs[:1] or u.crm_expense_manager_id

        expense_mgr_name = approver.name if (approver and approver.exists()) else ((u.crm_expense_manager_id and u.crm_expense_manager_id.name) or '')

        return {
            'id': u.id,
            'name': u.name or getattr(partner, 'name', '') or '',
            'login': u.login or '',
            'email': getattr(partner, 'email', '') or getattr(u, 'email', '') or '',
            'phone': phone_val or '',
            'mobile': mobile_val or '',
            'has_image': bool(u.image_128),
            'job_title': (u.crm_job_id and u.crm_job_id.name) or (emp and emp.job_title) or '',
            'department': (u.crm_department_id and u.crm_department_id.name) or (emp and emp.department_id and emp.department_id.name) or '',
            'manager': (u.crm_manager_id and u.crm_manager_id.name) or (emp and emp.parent_id and emp.parent_id.name) or '',
            'expense_manager': expense_mgr_name,
        }

    @api.model
    def save_my_profile_data(self, vals, user_id=None):
        uid = int(user_id) if user_id else self.env.user.id
        u = self.browse(uid).sudo()
        if not u.exists():
            u = self.env.user.sudo()

        new_login = vals.get('login', '').strip() if vals.get('login') else ''
        if new_login and new_login != u.login:
            existing = self.sudo().search([('login', '=ilike', new_login), ('id', '!=', u.id)], limit=1)
            if existing:
                return {'success': False, 'error': f"Login ID '{new_login}' is already in use by another user."}

        u_vals = {}
        p_vals = {}
        e_vals = {}
        emp = self.env['hr.employee'].sudo().search([('user_id', '=', u.id)], limit=1)
        if not emp and getattr(u, 'employee_id', False):
            emp = u.employee_id.sudo()

        for f in ['name', 'login', 'email', 'phone', 'mobile']:
            if f in vals and vals[f] is not None:
                val = vals[f].strip() if isinstance(vals[f], str) else vals[f]
                if hasattr(u, f):
                    u_vals[f] = val
                if u.partner_id and hasattr(u.partner_id, f) and f != 'login':
                    p_vals[f] = val
                if emp and f == 'mobile' and hasattr(emp, 'mobile_phone'):
                    e_vals['mobile_phone'] = val
                if emp and f == 'phone' and hasattr(emp, 'work_phone'):
                    e_vals['work_phone'] = val

        if u_vals:
            u.write(u_vals)
        if p_vals and u.partner_id:
            u.partner_id.sudo().write(p_vals)
        if e_vals and emp:
            emp.sudo().write(e_vals)

        return {'success': True}

    @api.model
    def check_can_assign_task(self, user_id=None):
        """Open task assignment: Any active internal employee can assign tasks."""
        uid = int(user_id) if user_id else self.env.user.id
        u = self.browse(uid).sudo()
        if not u.exists():
            return False
        return not u.share and u.active

    @api.model
    def check_can_manage_vouchers(self, user_id=None):
        """Check if logged-in or view-as user has voucher management rights (Admin, Global Manager, or Active Dept Approver)."""
        uid = int(user_id) if user_id else self.env.user.id
        u = self.browse(uid).sudo()
        if not u.exists():
            return False
        if u._is_admin() or u.has_group('base.group_system'):
            return True
        all_companies = self.env['res.company'].sudo().search([])
        authorized_ids = all_companies.mapped('crm_authorized_expense_manager_ids').ids
        if u.id in authorized_ids:
            return True
        return bool(self.env['hr.department'].sudo().search([
            ('voucher_approval_active', '=', True),
            '|',
            ('voucher_manager_id', '=', u.id),
            ('manager_user_id', '=', u.id),
        ], limit=1))

    @api.model
    def assign_team_task(self, target_user_id, title, note='', deadline=False, attachment_name='', attachment_data=''):
        """Creates an activity and sends a direct mail notification to the target user."""
        try:
            target_user = self.browse(int(target_user_id)).sudo()
            if not target_user.exists():
                return {'success': False, 'error': 'User not found'}

            sender = self.env.user.sudo()
            target_partner = target_user.partner_id.sudo() if target_user.partner_id else False
            if not target_partner:
                return {'success': False, 'error': 'Target partner not found'}

            clean_title = (title or '').strip()
            clean_note = (note or '').strip()

            # 1. Attachment if present
            attachment_ids = []
            if attachment_name and attachment_data:
                try:
                    att = self.env['ir.attachment'].sudo().create({
                        'name': attachment_name,
                        'datas': attachment_data,
                        'res_model': 'res.partner',
                        'res_id': target_partner.id,
                        'type': 'binary',
                    })
                    if att:
                        attachment_ids.append(att.id)
                except Exception:
                    pass

            # 2. Persist in crm.task.management
            try:
                task_rec = self.env['crm.task.management'].sudo().create({
                    'name': clean_title,
                    'assigned_to_id': target_user.id,
                    'assigned_by_id': sender.id,
                    'date_assigned': fields.Datetime.now(),
                    'date_deadline': deadline or fields.Date.today(),
                    'instructions': clean_note,
                    'attachment_name': attachment_name or '',
                    'attachment_file': attachment_data or False,
                    'state': 'pending',
                })
            except Exception:
                task_rec = False

            # 3. Notification Message
            body_text = f"<b>New Task: {clean_title}</b>"
            if clean_note:
                body_text += f"<br/>{clean_note}"
            if attachment_name:
                body_text += f"<br/><small style='color:#0b3d91;'>📎 Attached: {attachment_name}</small>"

            msg_vals = {
                'subject': clean_title,
                'body': body_text,
                'model': 'res.partner',
                'res_id': target_partner.id,
                'message_type': 'comment',
                'author_id': sender.partner_id.id if sender.partner_id else False,
                'partner_ids': [(6, 0, [target_partner.id])],
            }
            if attachment_ids:
                msg_vals['attachment_ids'] = [(6, 0, attachment_ids)]

            msg = self.env['mail.message'].sudo().create(msg_vals)

            return {'success': True, 'message_id': msg.id if msg else False}
        except Exception as e:
            return {'success': False, 'error': str(e)}

    @api.model
    def get_assignable_team_members(self, user_id=None, search_term=""):
        """Returns list of employees that this manager/admin can assign tasks to,
        filtered by subordinates, department, and managed sub-departments."""
        uid = int(user_id) if user_id else self.env.user.id
        u = self.browse(uid).sudo()
        if not u.exists():
            return []

        # Open assignment: Any internal employee can assign tasks to any active internal colleague
        all_users = self.sudo().search([('active', '=', True), ('share', '=', False)])
        allowed_uids = set(all_users.ids)

        if not allowed_uids:
            return []

        domain = [('id', 'in', list(allowed_uids)), ('active', '=', True), ('share', '=', False)]
        if search_term and search_term.strip():
            st = search_term.strip()
            domain.append('|')
            domain.append(('name', 'ilike', st))
            domain.append(('login', 'ilike', st))

        users = self.sudo().search(domain, order='name asc', limit=50)
        res = []
        for usr in users:
            e = self.env['hr.employee'].sudo().search([('user_id', '=', usr.id)], limit=1) or usr.employee_id
            job = (usr.crm_job_id and usr.crm_job_id.name) or (e and e.job_title) or ''
            dept = (usr.crm_department_id and usr.crm_department_id.name) or (e and e.department_id and e.department_id.name) or ''
            res.append({
                'id': usr.id,
                'name': usr.name,
                'email': usr.email or '',
                'login': usr.login or '',
                'job_title': job,
                'department': dept,
                'partner_id': usr.partner_id.id if usr.partner_id else usr.id,
            })
        return res

    @api.model
    def get_user_voucher_batch_domain(self, user_id=None):
        uid = int(user_id) if user_id else self.env.user.id
        u = self.browse(uid).sudo()
        if not u.exists():
            u = self.env.user.sudo()
        return u._get_voucher_batch_domain()

    def _get_voucher_batch_domain(self):
        """Record rule domain for Voucher Submissions (service.ticket.voucher.batch).
        - Draft vouchers: ONLY visible to the employee who created them.
        - Submitted/Processed vouchers: Visible to Admin, Global Managers, and Department Approvers.
        - Regular Employees: ONLY see their own vouchers.
        """
        self.ensure_one()
        own_domain = [
            '|', '|',
            ('user_id', '=', self.id),
            ('submitted_by_user_id', '=', self.id),
            ('line_ids.user_id', '=', self.id),
        ]

        if self._is_admin() or self.has_group('base.group_system'):
            # Admin sees their own (including drafts) + all submitted/processed vouchers of others
            return [
                '|',
                ('status', '!=', 'draft'),
                '|', ('user_id', '=', self.id), ('submitted_by_user_id', '=', self.id)
            ]

        all_companies = self.env['res.company'].sudo().search([])
        if self.id in all_companies.mapped('crm_authorized_expense_manager_ids').ids:
            # Global Managers see their own (including drafts) + all submitted/processed vouchers of others
            return [
                '|',
                ('status', '!=', 'draft'),
                '|', ('user_id', '=', self.id), ('submitted_by_user_id', '=', self.id)
            ]

        # Check if user is an active Department Voucher Approver or Department Head
        managed_depts = self.env['hr.department'].sudo().search([
            ('voucher_approval_active', '=', True),
            '|',
            ('voucher_manager_id', '=', self.id),
            ('manager_user_id', '=', self.id),
        ])
        
        all_dept_ids = set()
        for d in managed_depts:
            all_dept_ids.add(d.id)
            all_dept_ids.update(d.extra_department_ids.ids)

        direct_report_uids = self.env['res.users'].sudo().search([('crm_manager_id', '=', self.id)]).ids
        subordinate_uids = list(direct_report_uids)
        if all_dept_ids:
            dept_users = self.env['res.users'].sudo().search([
                '|',
                ('crm_department_id', 'in', list(all_dept_ids)),
                ('employee_id.department_id', 'in', list(all_dept_ids))
            ])
            subordinate_uids = list(set(subordinate_uids + dept_users.ids))

        if subordinate_uids:
            # Department/direct manager sees their own (including draft) + submitted vouchers of subordinates
            return [
                '|',
                '&', ('status', '!=', 'draft'), '|', ('user_id', 'in', subordinate_uids), ('submitted_by_user_id', 'in', subordinate_uids),
                '|', ('user_id', '=', self.id), ('submitted_by_user_id', '=', self.id)
            ]

        return own_domain

    def _get_voucher_line_domain(self):
        """Record rule domain for Voucher Lines (service.ticket.voucher.line).
        - Draft voucher lines: ONLY visible to the employee who created them.
        - Submitted/Processed lines: Visible to Admin, Global Managers, and Department Approvers.
        - Regular Employees: ONLY see their own voucher lines.
        """
        self.ensure_one()
        own_domain = [
            '|',
            ('user_id', '=', self.id),
            ('submitted_by_user_id', '=', self.id),
        ]

        if self._is_admin() or self.has_group('base.group_system'):
            return [
                '|',
                ('status', '!=', 'draft'),
                '|', ('user_id', '=', self.id), ('submitted_by_user_id', '=', self.id)
            ]

        all_companies = self.env['res.company'].sudo().search([])
        if self.id in all_companies.mapped('crm_authorized_expense_manager_ids').ids:
            return [
                '|',
                ('status', '!=', 'draft'),
                '|', ('user_id', '=', self.id), ('submitted_by_user_id', '=', self.id)
            ]

        managed_depts = self.env['hr.department'].sudo().search([
            ('voucher_approval_active', '=', True),
            '|',
            ('voucher_manager_id', '=', self.id),
            ('manager_user_id', '=', self.id),
        ])

        all_dept_ids = set()
        for d in managed_depts:
            all_dept_ids.add(d.id)
            all_dept_ids.update(d.extra_department_ids.ids)

        direct_report_uids = self.env['res.users'].sudo().search([('crm_manager_id', '=', self.id)]).ids
        subordinate_uids = list(direct_report_uids)
        if all_dept_ids:
            dept_users = self.env['res.users'].sudo().search([
                '|',
                ('crm_department_id', 'in', list(all_dept_ids)),
                ('employee_id.department_id', 'in', list(all_dept_ids))
            ])
            subordinate_uids = list(set(subordinate_uids + dept_users.ids))

        if subordinate_uids:
            return [
                '|',
                '&', ('status', '!=', 'draft'), '|', '|', ('department_id', 'in', list(all_dept_ids)), ('user_id', 'in', subordinate_uids), ('submitted_by_user_id', 'in', subordinate_uids),
                '|', ('user_id', '=', self.id), ('submitted_by_user_id', '=', self.id)
            ]

        return own_domain

    def _get_all_subordinates(self):
        """Recursively retrieves all subordinate user IDs down the entire management chain."""
        subordinates = self.env['res.users']
        current_users = self.sudo()
        visited = set(self.ids)
        while current_users:
            next_users = self.env['res.users'].sudo().search([('crm_manager_id', 'in', current_users.ids), ('id', 'not in', list(visited))])
            if not next_users:
                break
            subordinates |= next_users
            visited.update(next_users.ids)
            current_users = next_users
        return subordinates

    def _get_accessible_user_ids(self, perm_field='perm_lead_quote'):
        """Return all user IDs that this user is permitted to see according to their hierarchy/department."""
        self.ensure_one()
        u = self.sudo()
        # 2. Check permission level for the requested field
        user_perm = getattr(u, perm_field, None) if perm_field else None
        job_perm = getattr(u.crm_job_id, perm_field, None) if (u.crm_job_id and perm_field) else None
        perm = user_perm or job_perm or 'own'
        if perm == 'none':
            return []

        uids = set([u.id])
        if perm in ('all', 'admin'):
            all_users = self.env['res.users'].sudo().search([('share', '=', False)])
            return all_users.ids

        if perm in ('subordinates', 'department'):
            # 1. Direct and indirect subordinates
            uids.update(u.crm_subordinate_ids.ids)
            uids.update(u._get_all_subordinates().ids)

        if perm == 'department':
            depts = u.crm_department_ids | u.crm_department_id
            if u.crm_job_id:
                if u.crm_job_id.department_id:
                    depts |= u.crm_job_id.department_id
                if u.crm_job_id.sub_department_ids:
                    depts |= u.crm_job_id.sub_department_ids
            if u.employee_id and u.employee_id.department_id:
                depts |= u.employee_id.department_id

            all_dept_ids = self.env['hr.department'].sudo().search([('id', 'child_of', depts.ids)]).ids if depts else []
            if all_dept_ids:
                # 1. Direct from hr.employee (where Odoo stores real employee departments)
                dept_emps = self.env['hr.employee'].sudo().search([
                    ('department_id', 'in', all_dept_ids),
                    ('user_id', '!=', False)
                ])
                uids.update(dept_emps.mapped('user_id').ids)

                # 2. From res.users fields
                dept_users = self.env['res.users'].sudo().search([
                    '|',
                    ('crm_department_id', 'in', all_dept_ids),
                    ('crm_job_id.department_id', 'in', all_dept_ids)
                ])
                uids.update(dept_users.ids)

        can_unassigned = getattr(u, 'perm_view_unassigned', False) or (bool(u.crm_job_id) and getattr(u.crm_job_id, 'perm_view_unassigned', False))
        if can_unassigned:
            unassigned_users = self.env['res.users'].sudo().search([
                ('share', '=', False),
                '|', ('crm_job_id', '=', False), ('crm_department_id', '=', False)
            ])
            uids.update(unassigned_users.ids)
        elif not (u._is_admin() or u.has_group('base.group_system')):
            # Only filter out users who have NO job role at all (unassigned users)
            assigned_users = self.env['res.users'].sudo().search([
                ('id', 'in', list(uids)),
                '|',
                ('id', '=', u.id),
                ('crm_job_id', '!=', False)
            ])
            uids = set(assigned_users.ids)

        return list(uids)

    def _get_hierarchy_domain(self, perm_field, user_field='user_id'):
        """Return the exact record-rule domain based on user hierarchy permission."""
        self.ensure_one()
        perm = getattr(self, perm_field, None) or (getattr(self.crm_job_id, perm_field, None) if self.crm_job_id else 'own')
        if self._is_admin() or self.has_group('base.group_system') or perm in ('all', 'admin') or getattr(self, perm_field, None) in ('all', 'admin'):
            return [(1, '=', 1)]
        if perm in ('none', False):
            return [(0, '=', 1)]

        can_unassigned = getattr(self, 'perm_view_unassigned', False) or (bool(self.crm_job_id) and getattr(self.crm_job_id, 'perm_view_unassigned', False))

        if perm == 'own':
            # Own documents only: user sees strictly their own assigned records
            if user_field:
                if can_unassigned:
                    return [
                        '|', '|',
                        (user_field, '=', self.id),
                        (user_field, '=', False),
                        ('create_uid', '=', self.id),
                    ]
                return [(user_field, '=', self.id)]
            return [('create_uid', '=', self.id)]

        uids = self._get_accessible_user_ids(perm_field)
        if not uids:
            return [(0, '=', 1)]

        if user_field:
            if can_unassigned:
                unassigned_uids = self.env['res.users'].sudo().search([
                    ('share', '=', False),
                    '|', ('crm_job_id', '=', False), ('crm_department_id', '=', False)
                ]).ids
                all_allowed = list(set(uids + unassigned_uids))
                return [
                    '|', '|',
                    (user_field, 'in', all_allowed),
                    (user_field, '=', False),
                    ('create_uid', 'in', all_allowed),
                ]
            # When unchecked: strictly restricted to assigned users in their permission scope
            return [(user_field, 'in', uids)]

        return [('create_uid', 'in', uids)]

    @api.model
    def get_accessible_employees(self, perm_field='perm_lead_quote'):
        """Returns list of {id, name} of accessible users for the current user if more than 1 user is accessible."""
        user = self.env.user
        if user._is_admin() or user.has_group('base.group_system'):
            all_users = self.sudo().search([('share', '=', False), ('active', '=', True)], order='name asc')
            return [{'id': u.id, 'name': u.name} for u in all_users]

        uids = user._get_accessible_user_ids(perm_field)
        if len(uids) <= 1:
            return []
        users = self.sudo().browse(uids).filtered(lambda u: u.active and not u.share)
        return [{'id': u.id, 'name': u.name} for u in users.sorted('name')]

    def action_view_user_hierarchy(self):
        self.ensure_one()
        wizard = self.env['crm.user.hierarchy.wizard'].create({
            'user_id': self.id,
        })
        view = self.env.ref('custom_crm_extended.view_crm_user_hierarchy_wizard_form', raise_if_not_found=False)
        return {
            'name': f"Organization Chart - {self.name or self.login}",
            'type': 'ir.actions.act_window',
            'res_model': 'crm.user.hierarchy.wizard',
            'res_id': wizard.id,
            'view_mode': 'form',
            'views': [(view.id if view else False, 'form')],
            'target': 'new',
            'context': {
                'dialog_size': 'medium',
            },
        }

    def action_revoke_role(self):
        """Safely unassigns this role from the user without deleting the employee/user."""
        for user in self:
            if user.is_head_of_department or (user.crm_department_id and user.crm_department_id.manager_user_id.id == user.id):
                raise UserError(_(
                    "Cannot revoke %(name)s's role.\n\n"
                    "%(name)s is the appointed Department Head of '%(dept)s'. "
                    "Department Head roles cannot be revoked from here; they must be managed directly from the Department Master."
                ) % {'name': user.name or user.login, 'dept': user.crm_department_id.name if user.crm_department_id else ''})
            user.sudo().write({'crm_job_id': False})
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Position Revoked'),
                'message': _('Role position has been revoked from %s. The employee record was not deleted.') % (self.name or ''),
                'type': 'warning',
                'sticky': False,
            }
        }

    access_status_badge_html = fields.Html(
        string='Access Status',
        compute='_compute_access_status_badge_html',
        sanitize=False,
    )

    @api.depends('custom_perm_override')
    def _compute_access_status_badge_html(self):
        for user in self:
            if user.custom_perm_override:
                user.access_status_badge_html = '<span class="badge px-2 py-1" style="background-color: #fff3cd !important; color: #b45309 !important; border: 1px solid #f59e0b !important; font-weight: 600; font-size: 11px;"><i class="fa fa-sliders me-1"></i>Custom Access</span>'
            else:
                user.access_status_badge_html = '<span class="badge px-2 py-1" style="background-color: #f0f4ff !important; color: #0b3d91 !important; border: 1px solid #0b3d91 !important; font-weight: 600; font-size: 11px;">Standard Role</span>'

    def action_reset_user_permissions(self):
        self.ensure_one()
        if self.crm_job_id:
            self.sudo().write({'custom_perm_override': False})
            self._apply_job_permissions(self.crm_job_id, force=True)
            self.env.registry.clear_cache()
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Permissions Reset'),
                    'message': _('Permissions for %s have been reset to role defaults.') % (self.name or ''),
                    'type': 'success',
                    'sticky': False,
                }
            }
        return False

    def action_open_user_permissions(self):
        self.ensure_one()
        # Compute "All" checkboxes based on user's current permissions
        cust_all = bool(self.perm_customer_create and self.perm_customer_write and self.perm_customer_read and self.perm_customer_unlink)
        equip_all = bool(self.perm_equipment_create and self.perm_equipment_write and self.perm_equipment_read and self.perm_equipment_unlink)
        ticket_all = bool(self.perm_ticket_create and self.perm_ticket_write and self.perm_ticket_read and self.perm_ticket_unlink)
        amc_all = bool(self.perm_amc_create and self.perm_amc_write and self.perm_amc_read and self.perm_amc_unlink)
        prod_all = bool(self.perm_product_create and self.perm_product_write and self.perm_product_read and self.perm_product_unlink)
        exhib_all = bool(self.perm_exhibition_create and self.perm_exhibition_write and self.perm_exhibition_read and self.perm_exhibition_unlink)
        lead_all = bool(self.perm_lead_create and self.perm_lead_write and self.perm_lead_read and self.perm_lead_unlink)
        master_all = bool(cust_all and equip_all and ticket_all and amc_all and prod_all and exhib_all and lead_all)

        wizard = self.env['crm.user.access.control.wizard'].create({
            'user_id': self.id,
            'perm_lead_quote': self.perm_lead_quote or 'own',
            'perm_equipment': self.perm_equipment or 'own',
            'perm_service_ticket': self.perm_service_ticket or 'own',
            'perm_amc': self.perm_amc or 'own',
            'perm_master_select_all': master_all,
            'perm_customer_all': cust_all,
            'perm_customer_create': self.perm_customer_create,
            'perm_customer_write': self.perm_customer_write,
            'perm_customer_read': self.perm_customer_read,
            'perm_customer_unlink': self.perm_customer_unlink,
            'perm_equipment_all': equip_all,
            'perm_equipment_create': self.perm_equipment_create,
            'perm_equipment_write': self.perm_equipment_write,
            'perm_equipment_read': self.perm_equipment_read,
            'perm_equipment_unlink': self.perm_equipment_unlink,
            'perm_ticket_all': ticket_all,
            'perm_ticket_create': self.perm_ticket_create,
            'perm_ticket_write': self.perm_ticket_write,
            'perm_ticket_read': self.perm_ticket_read,
            'perm_ticket_unlink': self.perm_ticket_unlink,
            'perm_amc_all': amc_all,
            'perm_amc_create': self.perm_amc_create,
            'perm_amc_write': self.perm_amc_write,
            'perm_amc_read': self.perm_amc_read,
            'perm_amc_unlink': self.perm_amc_unlink,
            'perm_product_all': prod_all,
            'perm_product_create': self.perm_product_create,
            'perm_product_write': self.perm_product_write,
            'perm_product_read': self.perm_product_read,
            'perm_product_unlink': self.perm_product_unlink,
            'perm_product_stock_create': self.perm_product_stock_create,
            'perm_product_stock_write': self.perm_product_stock_write,
            'perm_product_stock_read': self.perm_product_stock_read,
            'perm_product_stock_unlink': self.perm_product_stock_unlink,
            'perm_exhibition_all': exhib_all,
            'perm_exhibition_create': self.perm_exhibition_create,
            'perm_exhibition_write': self.perm_exhibition_write,
            'perm_exhibition_read': self.perm_exhibition_read,
            'perm_exhibition_unlink': self.perm_exhibition_unlink,
            'perm_lead_all': lead_all,
            'perm_lead_create': self.perm_lead_create,
            'perm_lead_write': self.perm_lead_write,
            'perm_lead_read': self.perm_lead_read,
            'perm_lead_unlink': self.perm_lead_unlink,
            'perm_export': self.perm_export or 'none',
            'perm_log': self.perm_log or 'none',
            'perm_company': self.perm_company or 'none',
            'perm_view_unassigned': self.perm_view_unassigned,
        })

        view = self.env.ref('custom_crm_extended.view_crm_user_access_control_wizard_form', raise_if_not_found=False)
        return {
            'type': 'ir.actions.act_window',
            'name': _('Access Control — %s') % (self.name or ''),
            'res_model': 'crm.user.access.control.wizard',
            'res_id': wizard.id,
            'view_mode': 'form',
            'views': [(view.id if view else False, 'form')],
            'target': 'new',
        }

    @api.model
    def check_perm_log(self, target_user_id=None):
        """Returns True if user is admin or has perm_log == 'log'."""
        user = self.browse(target_user_id) if target_user_id else self.env.user
        if not user or not user.exists():
            user = self.env.user
        if user._is_admin() or user.has_group('base.group_system'):
            return True
        if user.perm_log in ('log', 'none'):
            return user.perm_log == 'log'
        if user.crm_job_id and user.crm_job_id.perm_log:
            return user.crm_job_id.perm_log == 'log'
        return False

    def check_perm_margin(self, target_user_id=None):
        """Returns True if user is admin or has perm_margin == 'margin'."""
        user = self.browse(target_user_id) if target_user_id else self.env.user
        if not user or not user.exists():
            user = self.env.user
        if user._is_admin() or user.has_group('base.group_system'):
            return True
        return getattr(user, 'perm_margin', 'none') == 'margin'

    perm_export = fields.Selection([
        ('none', 'No'),
        ('export', 'Yes'),
    ], string='Excel Export', default='none')

    perm_log = fields.Selection([
        ('none', 'No'),
        ('log', 'Yes'),
    ], string='Log View', default='none')

    perm_margin = fields.Selection([
        ('none', 'No'),
        ('margin', 'Yes'),
    ], string='Show Margin', default='none')

    perm_company = fields.Selection([
        ('none', 'No'),
        ('create', 'Yes'),
    ], string='Company Creation', default='none')

    perm_view_unassigned = fields.Boolean(
        string='Allow Viewing Unassigned Records',
        default=False,
        help='If enabled, this user can view unassigned records across the system in addition to their assigned scope.'
    )

    perm_lead_quote = fields.Selection([
        ('none', 'No'),
        ('own', 'User: Own Documents Only'),
        ('subordinates', 'Manager: Assigned Team Only'),
        ('department', 'Department: All Department & Sub-Dept Records'),
        ('all', 'All: All Company Records'),
    ], string='Lead & Quotation', default='own')

    perm_service_ticket = fields.Selection([
        ('none', 'No'),
        ('own', 'User: Own Documents Only'),
        ('subordinates', 'Manager: Assigned Team Only'),
        ('department', 'Department: All Department & Sub-Dept Records'),
        ('all', 'All: All Company Records'),
    ], string='Service Ticket', default='own')

    perm_amc = fields.Selection([
        ('none', 'No'),
        ('own', 'User: Own Documents Only'),
        ('subordinates', 'Manager: Assigned Team Only'),
        ('department', 'Department: All Department & Sub-Dept Records'),
        ('all', 'All: All Company Records'),
    ], string='AMC Contract', default='own')

    perm_equipment = fields.Selection([
        ('none', 'No'),
        ('own', 'User: Own Documents Only'),
        ('subordinates', 'Manager: Assigned Team Only'),
        ('department', 'Department: All Department & Sub-Dept Records'),
        ('all', 'All: All Company Records'),
    ], string='Equipment Master', default='own')

    perm_product_stock = fields.Selection([
        ('none', 'No'),
        ('own', 'User: Own Documents Only'),
        ('subordinates', 'Manager: Assigned Team Only'),
        ('department', 'Department: All Department & Sub-Dept Records'),
        ('all', 'All: All Company Records'),
    ], string='Product Stock', default='none')

    perm_product_stock = fields.Selection([
        ('none', 'No'),
        ('own', 'User: Own Documents Only'),
        ('subordinates', 'Manager: Assigned Team Only'),
        ('department', 'Department: All Department & Sub-Dept Records'),
        ('all', 'All: All Company Records'),
    ], string='Product Stock', default='own')

    custom_perm_override = fields.Boolean(
        string='Custom Permissions Override',
        default=False,
        copy=False,
        help='When enabled, this user has customized permissions that will not be overwritten by changes to Job Position / Role Master.'
    )

    def action_reset_job_permissions(self):
        """Manually re-sync user permissions back to their Job Position defaults."""
        for user in self:
            if user.crm_job_id:
                user._apply_job_permissions(user.crm_job_id, force=True)
                user.sudo().write({'custom_perm_override': False})

    perm_product_create = fields.Boolean(string='Create Product', default=False)
    perm_product_write = fields.Boolean(string='Update Product', default=False)
    perm_product_read = fields.Boolean(string='View Product', default=False)
    perm_product_unlink = fields.Boolean(string='Delete Product', default=False)

    perm_customer_create = fields.Boolean(string='Create Customer', default=False)
    perm_customer_write = fields.Boolean(string='Update Customer', default=False)
    perm_customer_read = fields.Boolean(string='View Customer', default=False)
    perm_customer_unlink = fields.Boolean(string='Delete Customer', default=False)

    perm_equipment_create = fields.Boolean(string='Create Equipment', default=False)
    perm_equipment_write = fields.Boolean(string='Update Equipment', default=False)
    perm_equipment_read = fields.Boolean(string='View Equipment', default=False)
    perm_equipment_unlink = fields.Boolean(string='Delete Equipment', default=False)

    perm_ticket_create = fields.Boolean(string='Create Ticket', default=False)
    perm_ticket_write = fields.Boolean(string='Update Ticket', default=False)
    perm_ticket_read = fields.Boolean(string='View Ticket', default=False)
    perm_ticket_unlink = fields.Boolean(string='Delete Ticket', default=False)

    perm_amc_create = fields.Boolean(string='Create AMC', default=False)
    perm_amc_write = fields.Boolean(string='Update AMC', default=False)
    perm_amc_read = fields.Boolean(string='View AMC', default=False)
    perm_amc_unlink = fields.Boolean(string='Delete AMC', default=False)

    perm_exhibition_create = fields.Boolean(string='Create Exhibition Contact', default=False)
    perm_exhibition_write = fields.Boolean(string='Update Exhibition Contact', default=False)
    perm_exhibition_read = fields.Boolean(string='View Exhibition Contact', default=False)
    perm_exhibition_unlink = fields.Boolean(string='Delete Exhibition Contact', default=False)

    perm_lead_create = fields.Boolean(string='Create Lead & Quote', default=True)
    perm_lead_write = fields.Boolean(string='Update Lead & Quote', default=True)
    perm_lead_read = fields.Boolean(string='View Lead & Quote', default=True)
    perm_lead_unlink = fields.Boolean(string='Delete Lead & Quote', default=False)

    perm_product_stock_create = fields.Boolean(string='Create Product Stock', default=False)
    perm_product_stock_write = fields.Boolean(string='Update Product Stock', default=False)
    perm_product_stock_read = fields.Boolean(string='View Product Stock', default=False)
    perm_product_stock_unlink = fields.Boolean(string='Delete Product Stock', default=False)

    is_left_employee = fields.Boolean(
        string='Employee Left',
        default=False,
        tracking=True,
        copy=False,
        help='Indicates whether this employee has left the company.'
    )
    invitation_state = fields.Selection([
        ('new', 'New'),
        ('pending', 'Pending Activation'),
        ('confirmed', 'Confirmed'),
        ('rejected', 'Invitation Rejected'),
    ], string='Invitation Status', default='new', tracking=True, copy=False)
    invitation_expires_at = fields.Datetime(string='Invitation Expires At', copy=False)
    reset_expires_at = fields.Datetime(string='Password Reset Expires At', copy=False)
    active_invitation_token = fields.Char(string='Active Invitation Token', copy=False)
    rejected_invitation_token = fields.Char(string='Last Rejected Invitation Token', copy=False)
    active_reset_token = fields.Char(string='Active Reset Token', copy=False)

    def _notify_security_setting_update(self, subject, content, mail_values=None, **kwargs):
        """Replace Odoo's built-in 'Security Update: Password Changed' (Powered by Odoo) with white-labeled Template 3."""
        subj_str = str(subject or '')
        cont_str = str(content or '')
        if (
            'Password Changed' in subj_str
            or 'password has been updated' in cont_str
            or subj_str == str(_("Security Update: Password Changed"))
        ):
            tmpl3 = self.env['auth.email.template'].sudo().search([('template_key', '=', 'password_changed')], limit=1)
            if tmpl3:
                if tmpl3.send_confirmation:
                    mail_server = self.env['ir.mail_server'].sudo().search([('active', '=', True)], limit=1)
                    for user in self:
                        recipient_email = user.email or user.partner_id.email or (user.login if '@' in (user.login or '') else False)
                        if recipient_email:
                            tmpl3.send_templated_email(
                                user=user,
                                recipient_email=recipient_email,
                                action_url='/web/session/logout?redirect=/web/login',
                                mail_server=mail_server,
                                raise_exception=False,
                            )
                return
        return super()._notify_security_setting_update(subject, content, mail_values=mail_values, **kwargs)

    def action_reset_password(self):
        """Send an invitation / activation email using Template 1 (auth.email.template) with friendly toast and error catch."""
        tmpl = self.env['auth.email.template'].sudo().search([('template_key', '=', 'employee_invitation')], limit=1)
        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url', '').rstrip('/')
        mail_server = self.env['ir.mail_server'].sudo().search([('active', '=', True)], limit=1)
        last_recipient = False

        for user in self:
            recipient_email = user.email or user.partner_id.email or (user.login if '@' in (user.login or '') else False)
            if not recipient_email:
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': 'Email Missing',
                        'message': 'Please provide an email address before sending an invitation.',
                        'type': 'warning',
                        'sticky': False,
                    }
                }
            last_recipient = recipient_email
            try:
                # Set validity hours dynamically from template if configured
                hours = 24
                if tmpl and tmpl.link_expiry_value:
                    val = tmpl.link_expiry_value
                    unit = tmpl.link_expiry_unit or 'hours'
                    hours = val * 24 if unit == 'days' else val
                    self.env['ir.config_parameter'].sudo().set_param('auth_signup.reset_password.validity.hours', str(hours))

                from datetime import timedelta
                import secrets
                exp_at = fields.Datetime.now() + timedelta(hours=hours)

                # 1. Generate a strictly user-bound invitation token (no signup_email= so shared emails never collide)
                inv_token = secrets.token_urlsafe(32)
                if inv_token == user.rejected_invitation_token:
                    inv_token = secrets.token_urlsafe(32)

                db_name = self.env.cr.dbname
                raw_signup = f"/web/signup?db={db_name}&token={inv_token}"
                raw_reject = f"/web/invitation/reject?db={db_name}&token={inv_token}"
                if tmpl:
                    signup_url = tmpl._normalize_action_url(raw_signup)
                    reject_url = tmpl._normalize_action_url(raw_reject)
                else:
                    signup_url = f"{base_url}{raw_signup}"
                    reject_url = f"{base_url}{raw_reject}"
                    if '34.14.132.247' in signup_url and ':8070' not in signup_url:
                        signup_url = signup_url.replace('34.14.132.247', '34.14.132.247:8070')
                        reject_url = reject_url.replace('34.14.132.247', '34.14.132.247:8070')

                # 2. Send using Template 1 (with inline CID logo so Gmail never clips or blocks the image)
                if tmpl:
                    tmpl.send_templated_email(
                        user=user,
                        recipient_email=recipient_email,
                        action_url=signup_url,
                        mail_server=mail_server,
                        raise_exception=True,
                        reject_url=reject_url,
                    )
                else:
                    company = user.company_id or self.env.company
                    comp_name = company.name if company else 'CRM'
                    user_smtp = mail_server.smtp_user if mail_server and mail_server.smtp_user else 'crm@yantradynamics.in'
                    mail_values = {
                        'subject': f"Welcome to {comp_name} - Set Your Password",
                        'body_html': f"<p>Hello {user.name},</p><p>Please use this link to set your password: <a href='{signup_url}'>Set Password</a></p>",
                        'email_to': recipient_email,
                        'email_from': f"{comp_name} <{user_smtp}>",
                        'auto_delete': True,
                    }
                    if mail_server:
                        mail_values['mail_server_id'] = mail_server.id
                    mail = self.env['mail.mail'].sudo().create(mail_values)
                    mail.send(raise_exception=True)

                user.write({
                    'invitation_state': 'pending',
                    'invitation_expires_at': exp_at,
                    'active_invitation_token': inv_token,
                })
            except Exception as e:
                import logging
                logging.getLogger(__name__).warning("Invitation email sending failed for user %s: %s", user.id, str(e))
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': 'Invitation Failed',
                        'message': f'Unable to send invitation email: {str(e)}',
                        'type': 'danger',
                        'sticky': True,
                    }
                }

        # If sent successfully, show friendly green toast and cleanly reload record
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Invitation Sent',
                'message': f'Invitation email sent successfully to {last_recipient or "the user"}!',
                'type': 'success',
                'sticky': False,
                'next': {
                    'type': 'ir.actions.client',
                    'tag': 'reload',
                }
            }
        }

    def action_create_employee_for_user(self):
        """Create official hr.employee profile ONLY when user accepts invitation & confirms account."""
        for user in self:
            if user.share or not user.id:
                continue
            existing = self.env['hr.employee'].sudo().search([('user_id', '=', user.id)], limit=1)
            if existing:
                continue

            emp_name = (user.partner_id.name or user.name or '').strip()
            if not emp_name:
                continue

            emp_vals = {
                'name': emp_name,
                'user_id': user.id,
                'work_email': user.email or user.login,
                'company_id': user.company_id.id if user.company_id else False,
                'department_id': user.crm_department_id.id if user.crm_department_id else False,
                'job_id': user.crm_job_id.id if user.crm_job_id else False,
                'expense_manager_id': user.crm_expense_manager_id.id if user.crm_expense_manager_id else False,
                'category_ids': [(6, 0, user.crm_employee_tag_ids.ids)] if user.crm_employee_tag_ids else [(5, 0, 0)],
            }
            if user.crm_manager_id:
                mgr = self.env['hr.employee'].sudo().search([('user_id', '=', user.crm_manager_id.id)], limit=1)
                emp_vals['parent_id'] = mgr.id if mgr else False

            new_emp = self.env['hr.employee'].with_context(skip_sync=True).sudo().create(emp_vals)
            user.write({'employee_id': new_emp.id})
            return new_emp

    def action_reject_invitation(self):
        """Mark user invitation as rejected, expire/invalidate their invitation token immediately, and reload."""
        for user in self:
            user.write({
                'invitation_state': 'rejected',
                'invitation_expires_at': False,
                'rejected_invitation_token': user.active_invitation_token or user.rejected_invitation_token,
                'active_invitation_token': False,
            })
            # Safely cancel/clear partner signup state if supported by this Odoo version
            if user.partner_id:
                partner_sudo = user.partner_id.sudo()
                if hasattr(partner_sudo, 'signup_cancel'):
                    try:
                        partner_sudo.signup_cancel()
                    except Exception:
                        pass
                elif 'signup_type' in partner_sudo._fields:
                    partner_sudo.write({'signup_type': False})
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Invitation Rejected',
                'message': 'The invitation has been rejected and the link has been invalidated.',
                'type': 'warning',
                'sticky': False,
                'next': {
                    'type': 'ir.actions.client',
                    'tag': 'reload',
                }
            }
        }

    def action_mark_employee_left(self):
        """Mark employee as left, disable login, and auto-unassign from active managerial roles."""
        for user in self:
            if user._is_admin() or user.id == 2:
                continue
            user.write({
                'is_left_employee': True,
                'active': True,
            })
            # 1. Auto-unassign as Department Head
            depts_as_head = self.env['hr.department'].sudo().search([('manager_user_id', '=', user.id)])
            if depts_as_head:
                depts_as_head.write({'manager_user_id': False})

            # 2. Auto-unassign as Senior Manager on Department
            depts_as_senior = self.env['hr.department'].sudo().search([('senior_manager_user_id', '=', user.id)])
            if depts_as_senior:
                depts_as_senior.write({'senior_manager_user_id': False})

            # 3. Auto-unassign as standard hr.department manager
            if user.employee_id:
                depts_as_emp_mgr = self.env['hr.department'].sudo().search([('manager_id', '=', user.employee_id.id)])
                if depts_as_emp_mgr:
                    depts_as_emp_mgr.write({'manager_id': False})

            # 4. Trigger recomputation of default_manager_id on all roles linked to their department
            if user.crm_department_id:
                jobs = self.env['hr.job'].sudo().search([('department_id', '=', user.crm_department_id.id)])
                if jobs:
                    jobs._compute_default_manager_id()

            # 5. Clear as direct manager on any subordinates
            subordinates = self.env['res.users'].sudo().search([('crm_manager_id', '=', user.id)])
            if subordinates:
                subordinates.write({'crm_manager_id': False})

    def action_mark_employee_active(self):
        """Re-activate left employee and remove the Left Employee ribbon."""
        for user in self:
            user.write({
                'is_left_employee': False,
                'active': True,
            })

    def _check_credentials(self, password, env):
        """Prevent login if employee has been marked as left."""
        if self.is_left_employee:
            from odoo.exceptions import AccessDenied
            raise AccessDenied("This employee account has been deactivated (Marked as Left).")
        return super()._check_credentials(password, env)


    def _apply_job_permissions(self, job, force=False):
        """Applies permissions defined on hr.job down to this user (1-way sync).
        If a user has manually customized their permissions (custom_perm_override=True),
        their permissions will NOT be overwritten unless force=True.
        """
        sales_grp = self.env.ref('sales_team.group_sale_salesman', raise_if_not_found=False)
        for user in self:
            if not user.id or user._is_admin() or user.has_group('base.group_system'):
                continue
            if not force and user.custom_perm_override:
                continue

            user_vals = {
                'perm_lead_quote': job.perm_lead_quote,
                'perm_export': job.perm_export,
                'perm_log': job.perm_log,
                'perm_company': job.perm_company,
                'perm_view_unassigned': job.perm_view_unassigned,
                'perm_service_ticket': job.perm_service_ticket,
                'perm_amc': job.perm_amc,
                'perm_equipment': job.perm_equipment,
                'perm_product_create': job.perm_product_create,
                'perm_product_write': job.perm_product_write,
                'perm_product_read': job.perm_product_read,
                'perm_product_unlink': job.perm_product_unlink,
                'perm_product_stock': job.perm_product_stock,
                'perm_product_stock_create': job.perm_product_stock_create,
                'perm_product_stock_write': job.perm_product_stock_write,
                'perm_product_stock_read': job.perm_product_stock_read,
                'perm_product_stock_unlink': job.perm_product_stock_unlink,
                'perm_customer_create': job.perm_customer_create,
                'perm_customer_write': job.perm_customer_write,
                'perm_customer_read': job.perm_customer_read,
                'perm_customer_unlink': job.perm_customer_unlink,
                'perm_equipment_create': job.perm_equipment_create,
                'perm_equipment_write': job.perm_equipment_write,
                'perm_equipment_read': job.perm_equipment_read,
                'perm_equipment_unlink': job.perm_equipment_unlink,
                'perm_ticket_create': job.perm_ticket_create,
                'perm_ticket_write': job.perm_ticket_write,
                'perm_ticket_read': job.perm_ticket_read,
                'perm_ticket_unlink': job.perm_ticket_unlink,
                'perm_amc_create': job.perm_amc_create,
                'perm_amc_write': job.perm_amc_write,
                'perm_amc_read': job.perm_amc_read,
                'perm_amc_unlink': job.perm_amc_unlink,
                'perm_exhibition_create': job.perm_exhibition_create,
                'perm_exhibition_write': job.perm_exhibition_write,
                'perm_exhibition_read': job.perm_exhibition_read,
                'perm_exhibition_unlink': job.perm_exhibition_unlink,
                'perm_lead_create': job.perm_lead_create,
                'perm_lead_write': job.perm_lead_write,
                'perm_lead_read': job.perm_lead_read,
                'perm_lead_unlink': job.perm_lead_unlink,
            }
            user.sudo().with_context(skip_sync=True).write(user_vals)
            if sales_grp and job.perm_lead_quote in ('own', 'subordinates', 'department', 'all', 'admin'):
                sales_grp.sudo().write({'user_ids': [(4, user.id)]})
            export_grp = self.env.ref('base.group_allow_export', raise_if_not_found=False)
            if export_grp:
                if job.perm_export == 'export':
                    export_grp.sudo().write({'user_ids': [(4, user.id)]})
                else:
                    export_grp.sudo().write({'user_ids': [(3, user.id)]})

    @api.depends('crm_department_id', 'crm_job_id', 'crm_job_id.sub_department_ids', 'crm_job_id.is_manager_role')
    def _compute_department_scope(self):
        for user in self:
            depts = self.env['hr.department']
            if user.crm_job_id and user.crm_job_id.is_manager_role and user.crm_job_id.sub_department_ids:
                depts |= user.crm_job_id.sub_department_ids.filtered(lambda d: d.id != user.crm_department_id.id)
            user.crm_department_ids = depts

    @api.depends('name', 'employee_ids')
    def _compute_employee_id(self):
        for user in self:
            if user.id:
                emp = self.env['hr.employee'].sudo().search([('user_id', '=', user.id)], limit=1)
                user.employee_id = emp.id if emp else False
            else:
                user.employee_id = False

    def _compute_employee_count(self):
        super()._compute_employee_count()
        for user in self:
            if not user.employee_count and user.id:
                emp_cnt = self.env['hr.employee'].sudo().search_count([('user_id', '=', user.id)])
                user.employee_count = emp_cnt

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            # 1. Use exact name as login username (never long email)
            if vals.get('name') and vals.get('login') == vals.get('email'):
                exact_name = vals['name'].strip()
                # If name already taken, keep original
                taken = self.sudo().search_count([('login', '=', exact_name)])
                if not taken:
                    vals['login'] = exact_name

        users = super().create(vals_list)
        self._assign_default_groups(users)
        for user, vals in zip(users, vals_list):
            if vals.get('crm_job_id'):
                job = self.env['hr.job'].browse(vals['crm_job_id'])
                user._apply_job_permissions(job)
            elif vals.get('perm_lead_quote'):
                user.write({'perm_lead_quote': vals['perm_lead_quote']})
        return users


    def write(self, vals):
        # Safeguard: Department Heads cannot have their Job Position or Department changed from User Form
        if not self.env.context.get('skip_sync') and not self.env.context.get('skip_head_check'):
            if 'crm_job_id' in vals or 'crm_department_id' in vals:
                for user in self:
                    head_dept = self.env['hr.department'].sudo().search([('manager_user_id', '=', user.id)], limit=1)
                    if head_dept:
                        new_job_id = vals.get('crm_job_id')
                        new_dept_id = vals.get('crm_department_id')
                        if 'crm_job_id' in vals and new_job_id != (user.crm_job_id.id if user.crm_job_id else False):
                            raise UserError(
                                _("%(name)s is currently the Department Head of '%(dept)s'.\n\n"
                                  "Department Head roles and transfers must be managed directly from the Department or Job Position Master.")
                                % {'name': user.name, 'dept': head_dept.name}
                            )
                        if 'crm_department_id' in vals and new_dept_id != (user.crm_department_id.id if user.crm_department_id else False):
                            raise UserError(
                                _("%(name)s is currently the Department Head of '%(dept)s'.\n\n"
                                  "Department Head assignments must be managed directly from the Department Master.")
                                % {'name': user.name, 'dept': head_dept.name}
                            )

        # 1. When archiving (active=False), release the login so new employees can reuse the name/login
        if vals.get('active') is False:
            for user in self:
                if user.active and user.login and not user.login.startswith('archived_'):
                    super(ResUsers, user).write({'login': f"archived_{user.id}_{user.login}"})

        # 2. When unarchiving (active=True), safely restore the original login if not taken
        elif vals.get('active') is True:
            for user in self:
                if not user.active and user.login and user.login.startswith(f"archived_{user.id}_"):
                    orig_login = user.login.split(f"archived_{user.id}_", 1)[1]
                    # Only restore if another user hasn't claimed it while archived
                    taken = self.env['res.users'].sudo().search_count([('login', '=', orig_login), ('id', '!=', user.id)])
                    if not taken:
                        super(ResUsers, user).write({'login': orig_login})
        # If permissions are being modified directly on the user (not via system sync), mark as custom override
        # Note: perm_margin is a standalone user setting (not in Job Position Master), so changing it does not trigger custom_perm_override
        perm_field_keys = [k for k in vals if k.startswith('perm_') and k != 'perm_margin']
        if perm_field_keys and not self.env.context.get('skip_sync') and 'custom_perm_override' not in vals:
            vals['custom_perm_override'] = True

        res = super().write(vals)

        # Auto-grant base Sales group if user has any Lead & Quote permission
        if 'perm_lead_quote' in vals and vals.get('perm_lead_quote') in ('own', 'subordinates', 'department', 'all', 'admin'):
            sales_grp = self.env.ref('sales_team.group_sale_salesman', raise_if_not_found=False)
            if sales_grp and self.ids:
                sales_grp.sudo().write({'user_ids': [(4, uid) for uid in self.ids]})

        if 'crm_job_id' in vals and vals['crm_job_id']:
            job = self.env['hr.job'].browse(vals['crm_job_id'])
            self._apply_job_permissions(job)
        elif 'crm_job_id' in vals and not vals['crm_job_id'] and not self.env.context.get('skip_role_clear'):
            vals['crm_department_id'] = False
            vals['crm_department_ids'] = [(5, 0, 0)]
            vals['crm_manager_id'] = False

        if 'perm_export' in vals:
            export_grp = self.env.ref('base.group_allow_export', raise_if_not_found=False)
            if export_grp and self.ids:
                if vals.get('perm_export') == 'export':
                    export_grp.sudo().write({'user_ids': [(4, uid) for uid in self.ids]})
                else:
                    export_grp.sudo().write({'user_ids': [(3, uid) for uid in self.ids]})

        if 'crm_voucher_department_ids' in vals and not self.env.context.get('skip_sync'):
            for user in self:
                for d in user.crm_voucher_department_ids:
                    if d.voucher_manager_id != user:
                        d.with_context(skip_sync=True).sudo().write({
                            'voucher_manager_id': user.id,
                            'voucher_approval_active': True,
                        })
                        d._sync_voucher_approver_to_members()

        if not self.env.context.get('skip_sync'):
            self.with_context(skip_sync=True)._sync_employee_records(self)

        if any(k in vals for k in ('crm_manager_id', 'crm_department_id', 'crm_job_id')) and not self.env.context.get('skip_sync'):
            for u in self:
                approver = self.env['service.ticket']._get_voucher_approver_for_employee(u)
                if approver and approver.id not in (1, 2):
                    open_batches = self.env['service.ticket.voucher.batch'].sudo().search([
                        ('user_id', '=', u.id),
                        ('status', 'in', ('draft', 'submitted')),
                        ('expense_manager_id', '!=', approver.id),
                    ])
                    if open_batches:
                        open_batches.write({'expense_manager_id': approver.id})
                    open_lines = self.env['service.ticket.voucher.line'].sudo().search([
                        ('user_id', '=', u.id),
                        ('status', 'in', ('draft', 'submitted')),
                        ('expense_manager_id', '!=', approver.id),
                    ])
                    if open_lines:
                        open_lines.write({'expense_manager_id': approver.id})

        # Instantly invalidate Odoo's cached record rule domains so list views sync live in real-time
        if any(k.startswith('perm_') or k in ('crm_job_id', 'custom_perm_override', 'crm_department_id', 'crm_manager_id') for k in vals):
            self.env.registry.clear_cache()

        return res


    def _assign_default_groups(self, users):
        try:
            all_companies = self.env['res.company'].sudo().search([])
            sales_grp = self.env.ref('sales_team.group_sale_salesman', raise_if_not_found=False)
            for user in users:
                if user.share or user._is_admin() or user.has_group('base.group_system'):
                    continue
                # Assign all companies if not already assigned
                c_ops = [(4, c.id) for c in all_companies if c not in user.company_ids]
                vals_to_sync = {}
                if c_ops:
                    vals_to_sync['company_ids'] = c_ops
                if vals_to_sync:
                    user.sudo().with_context(skip_sync=True).write(vals_to_sync)

                # Ensure base sales group is always active so quotation line access is never blocked
                if sales_grp and user not in sales_grp.users:
                    sales_grp.sudo().write({'user_ids': [(4, user.id)]})
        except Exception:
            pass

    def unlink(self):
        # Allow deletion for unlinked users (e.g. interns or test accounts without employee records, roles, or assigned CRM data).
        # Only block deletion if the user is linked to an active Employee, has an assigned Role/Department, or owns active CRM data.
        for user in self:
            if self.env.context.get('force_unlink_user'):
                continue

            # 1. Block if linked to an employee record or assigned a department/job role
            emp_exists = self.env['hr.employee'].sudo().search_count([('user_id', '=', user.id)]) > 0
            has_role = bool(user.crm_job_id or user.crm_department_id)
            if emp_exists or has_role:
                raise UserError(_("User '%s' cannot be deleted because they are assigned to an Employee profile or Job Role/Department! To remove this user from a department or position, please use Revoke instead, or Archive the user.") % (user.name or ''))

            # 2. Block if user is assigned to active CRM leads or sales orders
            has_leads = self.env['crm.lead'].sudo().search_count([('user_id', '=', user.id)]) > 0
            has_orders = self.env['sale.order'].sudo().search_count([('user_id', '=', user.id)]) > 0
            if has_leads or has_orders:
                raise UserError(_("User '%s' cannot be deleted because they have CRM leads or quotations assigned to them. Please reassign their records or Archive the user.") % (user.name or ''))

        # Safely delete linked hr.employee records first if any (for force_unlink_user)
        employees = self.env['hr.employee'].sudo().search([('user_id', 'in', self.ids)])
        if employees:
            employees.unlink()
        return super(ResUsers, self).unlink()

    def _sync_employee_records(self, users):
        for user in users:
            if user.share or not user.id:
                continue

            try:
                emp = self.env['hr.employee'].sudo().search([('user_id', '=', user.id)], limit=1)
                # If no employee exists yet, do NOTHING until admin clicks "Create Employee"
                if not emp:
                    continue

                employee_name = (user.partner_id.name or user.name or '').strip()
                if not employee_name:
                    continue

                emp_vals = {
                    'name': employee_name,
                    'work_email': user.email or user.login,
                    'company_id': user.company_id.id if user.company_id else False,
                    'department_id': user.crm_department_id.id if user.crm_department_id else False,
                    'job_id': user.crm_job_id.id if user.crm_job_id else False,
                    'expense_manager_id': user.crm_expense_manager_id.id if user.crm_expense_manager_id else False,
                    'category_ids': [(6, 0, user.crm_employee_tag_ids.ids)] if user.crm_employee_tag_ids else [(5, 0, 0)],
                }
                if user.crm_manager_id:
                    mgr = self.env['hr.employee'].sudo().search([('user_id', '=', user.crm_manager_id.id)], limit=1)
                    emp_vals['parent_id'] = mgr.id if mgr else False
                else:
                    emp_vals['parent_id'] = False

                emp.with_context(skip_sync=True).sudo().write(emp_vals)
            except Exception as e:
                pass

    @api.onchange('crm_job_id')
    def _onchange_crm_job_id_defaults(self):
        if self._origin.id:
            head_dept = self.env['hr.department'].sudo().search([('manager_user_id', '=', self._origin.id)], limit=1)
            if head_dept:
                self.crm_job_id = self._origin.crm_job_id
                return {
                    'warning': {
                        'title': _("Restricted Action: Department Head"),
                        'message': _(
                            "%(name)s is currently the Department Head of '%(dept)s'.\n\n"
                            "Department Head roles cannot be changed from the User Form. "
                            "Please manage Head of Department assignments directly from the Department Master or Job Position Master."
                        ) % {'name': self._origin.name, 'dept': head_dept.name}
                    }
                }

        if self.crm_job_id:
            dept = self.crm_job_id.department_id
            # Auto-assign Primary Department from Job Role
            if dept:
                self.crm_department_id = dept.id

            # Pre-fill Managed Sub-Departments from Job Role if defined
            if self.crm_job_id.sub_department_ids:
                self.crm_department_ids = [(6, 0, self.crm_job_id.sub_department_ids.ids)]
            else:
                self.crm_department_ids = [(5, 0, 0)]

            # Directly use the Job Role's configured Reporting Manager (e.g. Administrator for Managers)
            if self.crm_job_id.default_manager_id:
                self.crm_manager_id = self.crm_job_id.default_manager_id.id
            else:
                self.crm_manager_id = False
        else:
            self.crm_department_id = False
            self.crm_department_ids = [(5, 0, 0)]
            self.crm_manager_id = False

    @api.onchange('crm_department_id')
    def _onchange_crm_department_id_mismatch(self):
        if self._origin.id:
            head_dept = self.env['hr.department'].sudo().search([('manager_user_id', '=', self._origin.id)], limit=1)
            if head_dept and self.crm_department_id and self.crm_department_id.id != head_dept.id:
                self.crm_department_id = self._origin.crm_department_id
                return {
                    'warning': {
                        'title': _("Restricted Action: Department Head"),
                        'message': _(
                            "%(name)s is the Department Head of '%(dept)s'.\n\n"
                            "Department Head assignments cannot be changed from the User Form."
                        ) % {'name': self._origin.name, 'dept': head_dept.name}
                    }
                }

    @api.onchange('crm_manager_id')
    def _onchange_crm_manager_id_warning(self):
        pass

    @api.model
    def action_get_my_profile_data(self):
        """Fetch sanitized profile data for the current user to display in My Profile modal."""
        user = self.env.user
        partner = user.partner_id
        
        # Available timezones and languages
        timezones = [(tz, tz) for tz in self.env['res.users']._fields['tz'].selection(self)] if hasattr(self.env['res.users']._fields.get('tz'), 'selection') else []
        langs = self.env['res.lang'].sudo().search_read([('active', '=', True)], ['code', 'name'])

        return {
            'id': user.id,
            'name': user.name or '',
            'login': user.login or '',
            'email': user.email or partner.email or '',
            'phone': partner.phone or '',
            'mobile': partner.mobile or '',
            'image_128': user.image_128.decode('utf-8') if user.image_128 else False,
            'tz': user.tz or 'Asia/Calcutta',
            'lang': user.lang or 'en_US',
            'notification_type': user.notification_type or 'email',
            'job_title': user.crm_job_id.name if user.crm_job_id else (user.employee_id.job_title if user.employee_id else ''),
            'department': user.crm_department_id.name if user.crm_department_id else (user.employee_id.department_id.name if user.employee_id else ''),
            'manager': user.crm_manager_id.name if user.crm_manager_id else (user.employee_id.parent_id.name if user.employee_id and user.employee_id.parent_id else ''),
            'expense_manager': user.crm_expense_manager_id.name if user.crm_expense_manager_id else '',
            'timezones': timezones,
            'langs': [{'code': l['code'], 'name': l['name']} for l in langs],
        }

    @api.model
    def action_save_my_profile_data(self, vals):
        """Allows user to safely update their own editable profile details."""
        user = self.env.user
        partner = user.partner_id

        user_vals = {}
        partner_vals = {}

        if 'name' in vals and vals['name']:
            user_vals['name'] = vals['name'].strip()
            partner_vals['name'] = vals['name'].strip()
        if 'email' in vals:
            user_vals['email'] = (vals['email'] or '').strip()
            partner_vals['email'] = (vals['email'] or '').strip()
        if 'phone' in vals:
            partner_vals['phone'] = (vals['phone'] or '').strip()
        if 'mobile' in vals:
            partner_vals['mobile'] = (vals['mobile'] or '').strip()
        if 'tz' in vals and vals['tz']:
            user_vals['tz'] = vals['tz']
        if 'lang' in vals and vals['lang']:
            user_vals['lang'] = vals['lang']
        if 'notification_type' in vals and vals['notification_type']:
            user_vals['notification_type'] = vals['notification_type']
        if 'image_1920' in vals:
            user_vals['image_1920'] = vals['image_1920']

        if user_vals:
            user.sudo().write(user_vals)
        if partner_vals:
            partner.sudo().write(partner_vals)

        return {'success': True}

    @api.model
    def action_change_own_password(self, old_passwd, new_passwd, confirm_passwd):
        """Allows the currently logged in user to safely change their own password."""
        user = self.env.user
        if not user or user._is_public():
            return {'success': False, 'message': 'You must be logged in to change your password.'}

        if not old_passwd:
            return {'success': False, 'message': 'Please enter your current password.'}
        if not new_passwd:
            return {'success': False, 'message': 'Please enter a new password.'}
        if len(new_passwd) < 4:
            return {'success': False, 'message': 'New password must be at least 4 characters.'}
        if new_passwd != confirm_passwd:
            return {'success': False, 'message': 'New password and Confirm password do not match.'}

        # Verify old password
        verified = False
        db = self.env.cr.dbname

        # 1. Try standard ResUsers authenticate
        try:
            uid = type(self).authenticate(db, user.login, old_passwd, {'interactive': True})
            if uid == user.id:
                verified = True
        except Exception:
            pass

        # 2. Try _check_credentials with interactive dict
        if not verified:
            try:
                user.sudo()._check_credentials(old_passwd, {'interactive': True})
                verified = True
            except Exception:
                pass

        # 3. Try _check_credentials with single password argument
        if not verified:
            try:
                user.sudo()._check_credentials(old_passwd)
                verified = True
            except Exception:
                pass

        # 4. Try passlib CryptContext directly against user password hash
        if not verified:
            try:
                from passlib.context import CryptContext
                crypt_context = CryptContext(schemes=['pbkdf2_sha512', 'plaintext'], deprecated=['plaintext'])
                self.env.cr.execute("SELECT password FROM res_users WHERE id = %s", (user.id,))
                row = self.env.cr.fetchone()
                if row and row[0]:
                    verified = crypt_context.verify(old_passwd, row[0])
            except Exception:
                pass

        if not verified:
            return {'success': False, 'message': 'Incorrect current password. Please try again.'}

        # Update password
        try:
            user.sudo().write({'password': new_passwd})
            return {'success': True, 'message': 'Password changed successfully!'}
        except Exception as e:
            return {'success': False, 'message': f'Failed to update password: {str(e)}'}

class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    company_id = fields.Many2one('res.company', string='Company', default=False)
    expense_manager_id = fields.Many2one('res.users', string='Expense / Voucher Approver', domain="[('share', '=', False)]")

    def write(self, vals):
        res = super().write(vals)
        if 'crm_voucher_department_ids' in vals and not self.env.context.get('skip_sync'):
            for user in self:
                for d in user.crm_voucher_department_ids:
                    if d.voucher_manager_id != user:
                        d.with_context(skip_sync=True).sudo().write({
                            'voucher_manager_id': user.id,
                            'voucher_approval_active': True,
                        })
                        d._sync_voucher_approver_to_members()

        if not self.env.context.get('skip_sync'):
            self.with_context(skip_sync=True)._sync_user_records()
        return res

    def _sync_user_records(self):
        for emp in self:
            if not emp.user_id:
                continue
            user = emp.user_id.sudo()
            user_vals = {
                'crm_department_id': emp.department_id.id if emp.department_id else False,
                'crm_job_id': emp.job_id.id if emp.job_id else False,
                'crm_expense_manager_id': emp.expense_manager_id.id if emp.expense_manager_id else False,
                'crm_employee_tag_ids': [(6, 0, emp.category_ids.ids)] if emp.category_ids else [(5, 0, 0)],
            }
            if emp.parent_id and emp.parent_id.user_id:
                user_vals['crm_manager_id'] = emp.parent_id.user_id.id
            else:
                user_vals['crm_manager_id'] = False

            user.with_context(skip_sync=True).write(user_vals)

class HrJob(models.Model):
    _inherit = 'hr.job'

    @api.depends('name')
    def _compute_display_name(self):
        for job in self:
            job.display_name = job.name or ''

    def name_get(self):
        result = []
        for job in self:
            result.append((job.id, job.name or ''))
        return result

    @api.model
    def _name_search(self, name, domain=None, operator='ilike', limit=None, order=None):
        domain = list(domain or [])
        if name:
            domain = ['|', ('name', operator, name), ('department_id.name', operator, name)] + domain
        records = self.search(domain, limit=limit, order=order)
        return [(r.id, f"{r.name or ''} ({r.department_id.name if r.department_id else 'N/A'})") for r in records]

    @api.model
    def name_search(self, name='', domain=None, operator='ilike', limit=100):
        domain = list(domain or [])
        if name:
            domain = ['|', ('name', operator, name), ('department_id.name', operator, name)] + domain
        records = self.search(domain, limit=limit)
        return [(r.id, f"{r.name or ''} ({r.department_id.name if r.department_id else 'N/A'})") for r in records]

    company_id = fields.Many2one('res.company', string='Company', default=False)

    # 1. Primary Department (Home Base)
    department_id = fields.Many2one(
        'hr.department',
        string='Primary Department',
        ondelete='restrict',
        help='The main department where this role belongs.'
    )

    # Job Position Hierarchy: Parent Job (Reporting Job) & Subordinate Jobs
    parent_job_id = fields.Many2one(
        'hr.job',
        string='Parent Job Position',
        compute='_compute_parent_job_id',
        store=True,
        readonly=False,
        help='The senior job position that this role reports to.'
    )

    child_job_ids = fields.One2many(
        'hr.job',
        'parent_job_id',
        string='Subordinate Roles'
    )

    job_hierarchy_html = fields.Html(
        string='Role Hierarchy',
        compute='_compute_job_hierarchy_html',
        help='Visual hierarchy tree of job positions.'
    )

    @api.depends('is_manager_role', 'department_id', 'department_id.parent_id')
    def _compute_parent_job_id(self):
        for job in self:
            if not job.department_id:
                job.parent_job_id = False
                continue

            # Top Director role itself (Managing Director) has no parent
            top_director = self.search([
                ('is_manager_role', '=', True),
                ('department_id.parent_id', '=', False)
            ], limit=1)

            if top_director and job.id == top_director.id:
                job.parent_job_id = False
                continue

            if job.is_manager_role:
                parent_dept = job.department_id.parent_id
                if parent_dept:
                    parent_job = self.search([
                        ('department_id', '=', parent_dept.id),
                        ('is_manager_role', '=', True)
                    ], limit=1)
                    job.parent_job_id = parent_job.id if parent_job else (top_director.id if top_director else False)
                else:
                    # Manager in top department reports to the top director
                    job.parent_job_id = top_director.id if (top_director and top_director.id != job.id) else False
            else:
                # Regular staff role reports to this department's Manager Role
                mgr_job = self.search([
                    ('department_id', '=', job.department_id.id),
                    ('is_manager_role', '=', True),
                    ('id', '!=', job.id)
                ], limit=1)
                job.parent_job_id = mgr_job.id if mgr_job else (top_director.id if top_director else False)

    def _compute_job_hierarchy_html(self):
        all_jobs = self.search([])
        for job in self:
            directors = all_jobs.filtered(lambda j: not j.parent_job_id and any(w in (j.name or '').lower() for w in ['director', 'managing', 'owner', 'ceo', 'head']))
            if not directors:
                directors = all_jobs.filtered(lambda j: not j.parent_job_id and j.is_manager_role)
            if not directors:
                directors = all_jobs.filtered(lambda j: j.is_manager_role and (not j.department_id or not j.department_id.parent_id))
            root = directors[0] if directors else (job.parent_job_id or job)

            def render_node(node, current_id, is_child=False):
                is_active = (node.id == current_id)
                name_style = "font-weight: 700; color: #1e3a8a; background: #e0f2fe; padding: 0.2rem 0.55rem; border-radius: 0.35rem; border-left: 3px solid #0284c7; white-space: nowrap; display: inline-block;" if is_active else "color: #212529; font-weight: 400; font-size: 0.875rem; white-space: nowrap; padding: 0.2rem 0.55rem; display: inline-block;"
                
                cnt = self.env['res.users'].sudo().search_count([('crm_job_id', '=', node.id), ('share', '=', False)])
                if node.is_manager_role and node.department_id and (node.department_id.manager_user_id or node.department_id.manager_id):
                    cnt = max(cnt, 1)

                connector = '<span style="position: absolute; left: -1.25rem; top: -0.45rem; width: 0.95rem; height: 1.35rem; border-left: 1.5px solid #6c757d; border-bottom: 1.5px solid #6c757d; display: inline-block;"></span>' if is_child else ''
                badge_style = "background-color: #dee2e6; color: #212529; border-radius: 50rem; min-width: 1.75rem; height: 1.45rem; display: inline-flex; align-items: center; justify-content: center; font-size: 0.78rem; font-weight: 600; padding: 0 0.45rem; margin-left: auto;"

                html = f'''
                    <div style="position: relative; margin: 0.55rem 0;">
                        {connector}
                        <div style="display: flex; align-items: center; justify-content: space-between; width: 100%; min-height: 1.75rem;">
                            <span style="{name_style}">{node.name or "Untitled"}</span>
                            <span style="{badge_style}">{cnt}</span>
                        </div>
                '''

                children = all_jobs.filtered(lambda j: j.parent_job_id.id == node.id and j.id != node.id)
                if children:
                    html += '<div style="position: relative; margin-left: 1.5rem; padding-left: 1.15rem; border-left: 1.5px solid #6c757d;">'
                    for idx, child in enumerate(children):
                        is_last_child = (idx == len(children) - 1)
                        bottom_mask = '<span style="position: absolute; left: -1.15rem; top: 0.95rem; bottom: -0.55rem; width: 3px; background: #ffffff; margin-left: -2px;"></span>' if is_last_child else ''
                        child_connector = '<span style="position: absolute; left: -1.15rem; top: 0.95rem; width: 1.05rem; height: 1.5px; background: #6c757d; display: inline-block;"></span>'
                        child_is_active = (child.id == current_id)
                        child_name_style = "font-weight: 700; color: #1e3a8a; background: #e0f2fe; padding: 0.2rem 0.55rem; border-radius: 0.35rem; border-left: 3px solid #0284c7; white-space: nowrap; display: inline-block;" if child_is_active else "color: #212529; font-weight: 400; font-size: 0.875rem; white-space: nowrap; padding: 0.2rem 0.55rem; display: inline-block;"
                        
                        child_cnt = self.env['res.users'].sudo().search_count([('crm_job_id', '=', child.id), ('share', '=', False)])
                        if child.is_manager_role and child.department_id and (child.department_id.manager_user_id or child.department_id.manager_id):
                            child_cnt = max(child_cnt, 1)

                        html += f'''
                            <div style="position: relative; margin: 0.55rem 0;">
                                {bottom_mask}
                                {child_connector}
                                <div style="display: flex; align-items: center; justify-content: space-between; width: 100%; min-height: 1.75rem;">
                                    <span style="{child_name_style}">{child.name or "Untitled"}</span>
                                    <span style="{badge_style}">{child_cnt}</span>
                                </div>
                        '''
                        sub_children = all_jobs.filtered(lambda j: j.parent_job_id.id == child.id and j.id != child.id)
                        if sub_children:
                            html += '<div style="position: relative; margin-left: 1.5rem; padding-left: 1.15rem; border-left: 1.5px solid #6c757d;">'
                            for s_idx, sc in enumerate(sub_children):
                                is_last_sub = (s_idx == len(sub_children) - 1)
                                sub_bottom_mask = '<span style="position: absolute; left: -1.15rem; top: 0.95rem; bottom: -0.55rem; width: 3px; background: #ffffff; margin-left: -2px;"></span>' if is_last_sub else ''
                                sc_connector = '<span style="position: absolute; left: -1.15rem; top: 0.95rem; width: 1.05rem; height: 1.5px; background: #6c757d; display: inline-block;"></span>'
                                sc_is_active = (sc.id == current_id)
                                sc_name_style = "font-weight: 700; color: #1e3a8a; background: #e0f2fe; padding: 0.2rem 0.55rem; border-radius: 0.35rem; border-left: 3px solid #0284c7; white-space: nowrap; display: inline-block;" if sc_is_active else "color: #212529; font-weight: 400; font-size: 0.875rem; white-space: nowrap; padding: 0.2rem 0.55rem; display: inline-block;"
                                sc_cnt = self.env['res.users'].sudo().search_count([('crm_job_id', '=', sc.id), ('share', '=', False)])
                                html += f'''
                                    <div style="position: relative; margin: 0.55rem 0;">
                                        {sub_bottom_mask}
                                        {sc_connector}
                                        <div style="display: flex; align-items: center; justify-content: space-between; width: 100%; min-height: 1.75rem;">
                                            <span style="{sc_name_style}">{sc.name or "Untitled"}</span>
                                            <span style="{badge_style}">{sc_cnt}</span>
                                        </div>
                                    </div>
                                '''
                            html += '</div>'
                        html += '</div>'
                    html += '</div>'
                html += '</div>'
                return html

            tree_html = render_node(root, job.id, is_child=False)
            job.job_hierarchy_html = f'''
                <div style="width: 100%; display: block; font-family: inherit; padding: 0.25rem 0 1rem 0;">
                    {tree_html}
                </div>
            '''
        
    # 2. Managed Sub-Departments (Smaller departments managed under this role)
    sub_department_ids = fields.Many2many(
        'hr.department',
        'hr_job_sub_department_rel',
        'job_id',
        'department_id',
        string='Managed Sub-Departments',
        help='Specific sub-departments that this role is allowed to manage.'
    )

    # 3. Manager Role Toggle & Display
    is_manager_role = fields.Boolean(
        string='Is Department Head / Manager',
        default=False,
        help='Check if this role represents the head or manager of the department. If checked, this role reports to the parent department manager instead of this department itself.'
    )

    is_manager_str = fields.Selection([
        ('yes', 'Yes'),
        ('no', 'No'),
    ], string='Is Manager?', compute='_compute_is_manager_str', inverse='_inverse_is_manager_str', store=True)

    @api.depends('is_manager_role')
    def _compute_is_manager_str(self):
        for job in self:
            job.is_manager_str = 'yes' if job.is_manager_role else 'no'

    def _inverse_is_manager_str(self):
        for job in self:
            job.is_manager_role = (job.is_manager_str == 'yes')

    # 4. Reporting Manager (Auto-fetched from Primary Department or Parent Department)
    default_manager_id = fields.Many2one(
        'res.users',
        string='Reporting Manager',
        domain="[('share', '=', False)]",
        compute='_compute_default_manager_id',
        store=True,
        readonly=False,
        help='Default manager automatically suggested for users with this job position.',
    )

    user_ids = fields.One2many(
        'res.users',
        'crm_job_id',
        string='Assigned Users / Employees',
        domain="[('share', '=', False)]"
    )

    assigned_employee_ids = fields.Many2many(
        'res.users',
        'hr_job_assigned_user_rel',
        'job_id',
        'user_id',
        string='Assigned Employees',
        compute='_compute_assigned_employee_ids',
        inverse='_set_assigned_employee_ids',
        help='Active employees assigned this role, excluding the department manager.'
    )

    assigned_employee_count = fields.Integer(
        string='Employee Count',
        compute='_compute_assigned_employee_ids'
    )

    @api.depends('user_ids', 'user_ids.is_left_employee', 'department_id', 'department_id.manager_id', 'department_id.manager_id.user_id')
    def _compute_assigned_employee_ids(self):
        for job in self:
            mgr_user_id = job.department_id.manager_id.user_id.id if (job.department_id and job.department_id.manager_id and job.department_id.manager_id.user_id) else False
            active_users = job.user_ids.filtered(lambda u: not u.is_left_employee)
            if mgr_user_id and not job.is_manager_role:
                # Exclude the department manager from regular employee list!
                emps = active_users.filtered(lambda u: u.id != mgr_user_id)
            else:
                emps = active_users
            job.assigned_employee_ids = emps
            job.assigned_employee_count = len(emps)

    def _set_assigned_employee_ids(self):
        """When employees are added or removed in assigned_employee_ids, update their crm_job_id and sync permissions!"""
        for job in self:
            current_users = job.user_ids
            new_users = job.assigned_employee_ids

            # Users added
            added_users = new_users - current_users
            for u in added_users:
                vals_to_write = {'crm_job_id': job.id}
                if job.department_id:
                    vals_to_write['crm_department_id'] = job.department_id.id
                if job.default_manager_id:
                    vals_to_write['crm_manager_id'] = job.default_manager_id.id
                u.with_context(skip_head_check=True).sudo().write(vals_to_write)
                u._apply_job_permissions(job)

            # Users removed
            removed_users = current_users - new_users
            for u in removed_users:
                if (job.department_id and (job.department_id.manager_user_id.id == u.id or (job.department_id.manager_id and job.department_id.manager_id.user_id.id == u.id))) or u.is_head_of_department:
                    raise UserError(_(
                        "Cannot remove %(name)s from this position.\n\n"
                        "%(name)s is the appointed Department Head of '%(dept)s'. "
                        "Department Head assignments must be managed directly from the Department Master."
                    ) % {'name': u.name or u.login, 'dept': job.department_id.name if job.department_id else ''})
                u.with_context(skip_head_check=True).sudo().write({'crm_job_id': False})

    def action_revoke_employee(self):
        """Action button on the row to revoke an employee from this role."""
        user_id = self.env.context.get('revoke_user_id') or self.env.context.get('active_id') or self.env.context.get('default_user_id')
        if user_id:
            user = self.env['res.users'].browse(user_id)
            if user.exists() and user.crm_job_id.id == self.id:
                user.sudo().write({'crm_job_id': False})
        return True

    def action_open_user_permissions(self):
        user_id = self.env.context.get('active_id') or self.env.context.get('default_user_id') or self.env.context.get('user_id')
        if user_id:
            user = self.env['res.users'].browse(user_id)
            if user.exists():
                return user.action_open_user_permissions()
        return True

    def action_view_user_hierarchy(self):
        user_id = self.env.context.get('active_id') or self.env.context.get('default_user_id') or self.env.context.get('user_id')
        if user_id:
            user = self.env['res.users'].browse(user_id)
            if user.exists():
                return user.action_view_user_hierarchy()
        return True

    def action_revoke_role(self):
        user_id = self.env.context.get('active_id') or self.env.context.get('default_user_id') or self.env.context.get('user_id')
        if user_id:
            user = self.env['res.users'].browse(user_id)
            if user.exists():
                return user.action_revoke_role()
        return True

    def action_reset_user_permissions(self):
        user_id = self.env.context.get('active_id') or self.env.context.get('default_user_id') or self.env.context.get('user_id')
        if user_id:
            user = self.env['res.users'].browse(user_id)
            if user.exists():
                return user.action_reset_user_permissions()
        return True

    def action_cancel_to_list(self):
        """Cancel button action: directly returns to Job Positions list view instead of Dashboard."""
        action = self.env.ref('hr.action_hr_job', raise_if_not_found=False)
        if action:
            res = action.read()[0]
            res['target'] = 'current'
            return res
        return {
            'type': 'ir.actions.act_window',
            'name': 'Job Positions',
            'res_model': 'hr.job',
            'view_mode': 'list,form',
            'target': 'current',
        }

    @api.depends('department_id', 'department_id.manager_user_id', 'department_id.senior_manager_user_id', 'department_id.manager_id', 'department_id.manager_id.user_id', 'department_id.parent_id', 'department_id.parent_id.manager_id', 'is_manager_role')
    def _compute_default_manager_id(self):
        for rec in self:
            if not rec.department_id:
                rec.default_manager_id = False
                continue

            dept = rec.department_id
            top_director = self.search([
                ('is_manager_role', '=', True),
                ('department_id.parent_id', '=', False)
            ], limit=1)
            top_director_user = (dept.manager_user_id or dept.senior_manager_user_id) if (top_director and top_director.id == rec.id) else (top_director.default_manager_id if top_director else False)

            if rec.is_manager_role:
                if dept.senior_manager_user_id and not dept.senior_manager_user_id.is_left_employee:
                    rec.default_manager_id = dept.senior_manager_user_id.id
                elif dept.parent_id and dept.parent_id.manager_user_id and not dept.parent_id.manager_user_id.is_left_employee:
                    rec.default_manager_id = dept.parent_id.manager_user_id.id
                elif dept.parent_id and dept.parent_id.manager_id and dept.parent_id.manager_id.user_id and not dept.parent_id.manager_id.user_id.is_left_employee:
                    rec.default_manager_id = dept.parent_id.manager_id.user_id.id
                elif dept.manager_user_id and not dept.manager_user_id.is_left_employee and dept.manager_user_id.id != self.env.user.id:
                    rec.default_manager_id = dept.manager_user_id.id
                else:
                    admin_user = self.env.ref('base.user_admin', raise_if_not_found=False) or self.env['res.users'].browse(2)
                    rec.default_manager_id = self.env.ref('base.user_admin').id
            else:
                if dept.manager_user_id and not dept.manager_user_id.is_left_employee:
                    rec.default_manager_id = dept.manager_user_id.id
                elif dept.manager_id and dept.manager_id.user_id and not dept.manager_id.user_id.is_left_employee:
                    rec.default_manager_id = dept.manager_id.user_id.id
                else:
                    admin_user = self.env.ref('base.user_admin', raise_if_not_found=False) or self.env['res.users'].browse(2)
                    rec.default_manager_id = self.env.ref('base.user_admin').id

    @api.onchange('department_id', 'is_manager_role')
    def _onchange_department_id_fetch_manager(self):
        """When Primary Department or is_manager_role changes, auto-fetch reporting manager."""
        if not self.department_id:
            self.default_manager_id = False
            return

        dept = self.department_id
        if self.is_manager_role:
            if dept.senior_manager_user_id:
                self.default_manager_id = dept.senior_manager_user_id.id
            elif dept.parent_id and dept.parent_id.manager_user_id:
                self.default_manager_id = dept.parent_id.manager_user_id.id
            elif dept.parent_id and dept.parent_id.manager_id and dept.parent_id.manager_id.user_id:
                self.default_manager_id = dept.parent_id.manager_id.user_id.id
            elif dept.manager_user_id:
                self.default_manager_id = dept.manager_user_id.id
            else:
                self.default_manager_id = self.env.ref('base.user_admin').id
        else:
            if dept.manager_user_id:
                self.default_manager_id = dept.manager_user_id.id
            elif dept.manager_id and dept.manager_id.user_id:
                self.default_manager_id = dept.manager_id.user_id.id
            else:
                self.default_manager_id = self.env.ref('base.user_admin').id

    perm_lead_quote = fields.Selection([
        ('none', 'No'),
        ('own', 'User: Own Documents Only'),
        ('subordinates', 'Manager: Assigned Team Only'),
        ('department', 'Department: All Department & Sub-Dept Records'),
        ('all', 'All: All Company Records'),
    ], string='Lead & Quotation', default='own')

    perm_service_ticket = fields.Selection([
        ('none', 'No'),
        ('own', 'User: Own Documents Only'),
        ('subordinates', 'Manager: Assigned Team Only'),
        ('department', 'Department: All Department & Sub-Dept Records'),
        ('all', 'All: All Company Records'),
    ], string='Service Ticket', default='none')

    perm_amc = fields.Selection([
        ('none', 'No'),
        ('own', 'User: Own Documents Only'),
        ('subordinates', 'Manager: Assigned Team Only'),
        ('department', 'Department: All Department & Sub-Dept Records'),
        ('all', 'All: All Company Records'),
    ], string='AMC Contract', default='none')

    perm_equipment = fields.Selection([
        ('none', 'No'),
        ('own', 'User: Own Documents Only'),
        ('subordinates', 'Manager: Assigned Team Only'),
        ('department', 'Department: All Department & Sub-Dept Records'),
        ('all', 'All: All Company Records'),
    ], string='Equipment Master', default='own')

    perm_product_stock = fields.Selection([
        ('none', 'No'),
        ('own', 'User: Own Documents Only'),
        ('subordinates', 'Manager: Assigned Team Only'),
        ('department', 'Department: All Department & Sub-Dept Records'),
        ('all', 'All: All Company Records'),
    ], string='Product Stock', default='none')
    perm_product_stock_create = fields.Boolean(string='Create Product Stock', default=False)
    perm_product_stock_write = fields.Boolean(string='Update Product Stock', default=False)
    perm_product_stock_read = fields.Boolean(string='View Product Stock', default=False)
    perm_product_stock_unlink = fields.Boolean(string='Delete Product Stock', default=False)

    perm_product_create = fields.Boolean(string='Create Product', default=False)
    perm_product_write = fields.Boolean(string='Update Product', default=False)
    perm_product_read = fields.Boolean(string='View Product', default=False)
    perm_product_unlink = fields.Boolean(string='Delete Product', default=False)

    perm_exhibition_create = fields.Boolean(string='Create Exhibition Contact', default=False)
    perm_exhibition_write = fields.Boolean(string='Update Exhibition Contact', default=False)
    perm_exhibition_read = fields.Boolean(string='View Exhibition Contact', default=False)
    perm_exhibition_unlink = fields.Boolean(string='Delete Exhibition Contact', default=False)

    perm_lead_create = fields.Boolean(string='Create Lead & Quote', default=True)
    perm_lead_write = fields.Boolean(string='Update Lead & Quote', default=True)
    perm_lead_read = fields.Boolean(string='View Lead & Quote', default=True)
    perm_lead_unlink = fields.Boolean(string='Delete Lead & Quote', default=False)

    perm_customer_create = fields.Boolean(string='Create Customer', default=False)
    perm_customer_write = fields.Boolean(string='Update Customer', default=False)
    perm_customer_read = fields.Boolean(string='View Customer', default=False)
    perm_customer_unlink = fields.Boolean(string='Delete Customer', default=False)

    perm_equipment_create = fields.Boolean(string='Create Equipment', default=False)
    perm_equipment_write = fields.Boolean(string='Update Equipment', default=False)
    perm_equipment_read = fields.Boolean(string='View Equipment', default=False)
    perm_equipment_unlink = fields.Boolean(string='Delete Equipment', default=False)

    perm_ticket_create = fields.Boolean(string='Create Ticket', default=False)
    perm_ticket_write = fields.Boolean(string='Update Ticket', default=False)
    perm_ticket_read = fields.Boolean(string='View Ticket', default=False)
    perm_ticket_unlink = fields.Boolean(string='Delete Ticket', default=False)

    perm_amc_create = fields.Boolean(string='Create AMC', default=False)
    perm_amc_write = fields.Boolean(string='Update AMC', default=False)
    perm_amc_read = fields.Boolean(string='View AMC', default=False)
    perm_amc_unlink = fields.Boolean(string='Delete AMC', default=False)

    perm_export = fields.Selection([
        ('none', 'No'),
        ('export', 'Yes'),
    ], string='Excel Export', default='none')

    perm_log = fields.Selection([
        ('none', 'No'),
        ('log', 'Yes'),
    ], string='Log View', default='none')

    perm_company = fields.Selection([
        ('none', 'No'),
        ('create', 'Yes'),
    ], string='Company Creation', default='none')

    perm_view_unassigned = fields.Boolean(
        string='Allow Viewing Unassigned Records',
        default=False,
        help='If enabled, this user can view unassigned records across the system in addition to their assigned scope.'
    )

    # Master "Select All" toggles for each entity
    perm_customer_all = fields.Boolean(string='All', default=False)
    perm_equipment_all = fields.Boolean(string='All', default=False)
    perm_ticket_all = fields.Boolean(string='All', default=False)
    perm_amc_all = fields.Boolean(string='All', default=False)
    perm_product_all = fields.Boolean(string='All', default=False)
    perm_product_stock_all = fields.Boolean(string='All', default=False)
    perm_exhibition_all = fields.Boolean(string='All', default=False)
    perm_lead_all = fields.Boolean(string='All', default=False)
    perm_master_select_all = fields.Boolean(string='Select All Masters', default=False)

    @api.onchange('perm_master_select_all')
    def _onchange_perm_master_select_all(self):
        val = self.perm_master_select_all
        self.perm_customer_all = val
        self.perm_equipment_all = val
        self.perm_ticket_all = val
        self.perm_amc_all = val
        self.perm_product_all = val
        self.perm_exhibition_all = val
        self.perm_lead_all = val
        self._onchange_perm_customer_all()
        self._onchange_perm_equipment_all()
        self._onchange_perm_ticket_all()
        self._onchange_perm_amc_all()
        self._onchange_perm_product_all()
        self._onchange_perm_exhibition_all()
        self._onchange_perm_lead_all()

    @api.onchange('perm_customer_all')
    def _onchange_perm_customer_all(self):
        val = self.perm_customer_all
        if not val and not (self.perm_customer_create and self.perm_customer_write and self.perm_customer_read and self.perm_customer_unlink):
            return
        self.perm_customer_create = self.perm_customer_write = self.perm_customer_read = self.perm_customer_unlink = val

    @api.onchange('perm_equipment_all')
    def _onchange_perm_equipment_all(self):
        val = self.perm_equipment_all
        if not val and not (self.perm_equipment_create and self.perm_equipment_write and self.perm_equipment_read and self.perm_equipment_unlink):
            return
        self.perm_equipment_create = self.perm_equipment_write = self.perm_equipment_read = self.perm_equipment_unlink = val

    @api.onchange('perm_ticket_all')
    def _onchange_perm_ticket_all(self):
        val = self.perm_ticket_all
        if not val and not (self.perm_ticket_create and self.perm_ticket_write and self.perm_ticket_read and self.perm_ticket_unlink):
            return
        self.perm_ticket_create = self.perm_ticket_write = self.perm_ticket_read = self.perm_ticket_unlink = val

    @api.onchange('perm_amc_all')
    def _onchange_perm_amc_all(self):
        val = self.perm_amc_all
        if not val and not (self.perm_amc_create and self.perm_amc_write and self.perm_amc_read and self.perm_amc_unlink):
            return
        self.perm_amc_create = self.perm_amc_write = self.perm_amc_read = self.perm_amc_unlink = val

    @api.onchange('perm_product_all')
    def _onchange_perm_product_all(self):
        val = self.perm_product_all
        if not val and not (self.perm_product_create and self.perm_product_write and self.perm_product_read and self.perm_product_unlink):
            return
        self.perm_product_create = self.perm_product_write = self.perm_product_read = self.perm_product_unlink = val

    @api.onchange('perm_product_stock_all')
    def _onchange_perm_product_stock_all(self):
        val = self.perm_product_stock_all
        if not val and not (self.perm_product_stock_create and self.perm_product_stock_write and self.perm_product_stock_read and self.perm_product_stock_unlink):
            return
        self.perm_product_stock_create = self.perm_product_stock_write = self.perm_product_stock_read = self.perm_product_stock_unlink = val

    @api.onchange('perm_exhibition_all')
    def _onchange_perm_exhibition_all(self):
        val = self.perm_exhibition_all
        if not val and not (self.perm_exhibition_create and self.perm_exhibition_write and self.perm_exhibition_read and self.perm_exhibition_unlink):
            return
        self.perm_exhibition_create = self.perm_exhibition_write = self.perm_exhibition_read = self.perm_exhibition_unlink = val

    @api.onchange('perm_lead_all')
    def _onchange_perm_lead_all(self):
        val = self.perm_lead_all
        if not val and not (self.perm_lead_create and self.perm_lead_write and self.perm_lead_read and self.perm_lead_unlink):
            return
        self.perm_lead_create = self.perm_lead_write = self.perm_lead_read = self.perm_lead_unlink = val

    @api.onchange(
        'perm_customer_create', 'perm_customer_write', 'perm_customer_read', 'perm_customer_unlink',
        'perm_equipment_create', 'perm_equipment_write', 'perm_equipment_read', 'perm_equipment_unlink',
        'perm_ticket_create', 'perm_ticket_write', 'perm_ticket_read', 'perm_ticket_unlink',
        'perm_amc_create', 'perm_amc_write', 'perm_amc_read', 'perm_amc_unlink',
        'perm_product_create', 'perm_product_write', 'perm_product_read', 'perm_product_unlink',
        'perm_product_stock_create', 'perm_product_stock_write', 'perm_product_stock_read', 'perm_product_stock_unlink',
        'perm_exhibition_create', 'perm_exhibition_write', 'perm_exhibition_read', 'perm_exhibition_unlink',
        'perm_lead_create', 'perm_lead_write', 'perm_lead_read', 'perm_lead_unlink',
    )
    def _onchange_perm_crud_items(self):
        self.perm_customer_all = bool(self.perm_customer_create and self.perm_customer_write and self.perm_customer_read and self.perm_customer_unlink)
        self.perm_equipment_all = bool(self.perm_equipment_create and self.perm_equipment_write and self.perm_equipment_read and self.perm_equipment_unlink)
        self.perm_ticket_all = bool(self.perm_ticket_create and self.perm_ticket_write and self.perm_ticket_read and self.perm_ticket_unlink)
        self.perm_amc_all = bool(self.perm_amc_create and self.perm_amc_write and self.perm_amc_read and self.perm_amc_unlink)
        self.perm_product_all = bool(self.perm_product_create and self.perm_product_write and self.perm_product_read and self.perm_product_unlink)
        self.perm_product_stock_all = bool(self.perm_product_stock_create and self.perm_product_stock_write and self.perm_product_stock_read and self.perm_product_stock_unlink)
        self.perm_exhibition_all = bool(self.perm_exhibition_create and self.perm_exhibition_write and self.perm_exhibition_read and self.perm_exhibition_unlink)
        self.perm_lead_all = bool(self.perm_lead_create and self.perm_lead_write and self.perm_lead_read and self.perm_lead_unlink)

    user_count = fields.Integer(string='Users with this Role', compute='_compute_user_count')

    def _compute_user_count(self):
        for job in self:
            job.user_count = self.env['res.users'].search_count([('crm_job_id', '=', job.id), ('share', '=', False)])

    def _compute_employees(self):
        super()._compute_employees()
        for job in self:
            # Count users assigned to this role
            crm_users = self.env['res.users'].search([('crm_job_id', '=', job.id), ('share', '=', False)])
            count = len(crm_users)
            # If manager role and department has a manager assigned, ensure count is at least 1
            if job.is_manager_role and job.department_id and (job.department_id.manager_user_id or job.department_id.manager_id):
                count = max(count, 1)
            job.no_of_employee = count

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if 'is_manager_role' in vals or 'department_id' in vals:
                dept_id = vals.get('department_id')
                is_mgr = vals.get('is_manager_role', False)
                dept = self.env['hr.department'].browse(dept_id) if dept_id else False
                if is_mgr:
                    if dept and dept.senior_manager_user_id:
                        vals['default_manager_id'] = dept.senior_manager_user_id.id
                    else:
                        parent_dept = dept.parent_id if dept else False
                        if parent_dept and parent_dept.manager_user_id:
                            vals['default_manager_id'] = parent_dept.manager_user_id.id
                        elif parent_dept and parent_dept.manager_id and parent_dept.manager_id.user_id:
                            vals['default_manager_id'] = parent_dept.manager_id.user_id.id
                        else:
                            admin_user = self.env.ref('base.user_admin', raise_if_not_found=False) or self.env['res.users'].browse(2)
                            vals['default_manager_id'] = admin_user.id if admin_user else False
                else:
                    if dept and dept.manager_user_id:
                        vals['default_manager_id'] = dept.manager_user_id.id
                    elif dept and dept.manager_id and dept.manager_id.user_id:
                        vals['default_manager_id'] = dept.manager_id.user_id.id
                    else:
                        vals['default_manager_id'] = False
        return super().create(vals_list)

    def write(self, vals):
        if 'is_manager_role' in vals or 'department_id' in vals:
            for job in self:
                is_mgr = vals.get('is_manager_role', job.is_manager_role)
                dept_id = vals.get('department_id', job.department_id.id if job.department_id else False)
                dept = self.env['hr.department'].browse(dept_id) if dept_id else False
                if is_mgr:
                    if dept and dept.senior_manager_user_id:
                        vals['default_manager_id'] = dept.senior_manager_user_id.id
                    else:
                        parent_dept = dept.parent_id if dept else False
                        if parent_dept and parent_dept.manager_user_id:
                            vals['default_manager_id'] = parent_dept.manager_user_id.id
                        elif parent_dept and parent_dept.manager_id and parent_dept.manager_id.user_id:
                            vals['default_manager_id'] = parent_dept.manager_id.user_id.id
                        else:
                            admin_user = self.env.ref('base.user_admin', raise_if_not_found=False) or self.env['res.users'].browse(2)
                            vals['default_manager_id'] = admin_user.id if admin_user else False
                else:
                    if dept and dept.manager_user_id:
                        vals['default_manager_id'] = dept.manager_user_id.id
                    elif dept and dept.manager_id and dept.manager_id.user_id:
                        vals['default_manager_id'] = dept.manager_id.user_id.id
                    else:
                        vals['default_manager_id'] = False

        res = super().write(vals)
        perm_keys = [
            'perm_lead_quote', 'perm_service_ticket', 'perm_amc', 'perm_equipment', 'perm_product_stock',
            'perm_product_create', 'perm_product_write', 'perm_product_read', 'perm_product_unlink',
            'perm_product_stock_create', 'perm_product_stock_write', 'perm_product_stock_read', 'perm_product_stock_unlink',
            'perm_customer_create', 'perm_customer_write', 'perm_customer_read', 'perm_customer_unlink',
            'perm_equipment_create', 'perm_equipment_write', 'perm_equipment_read', 'perm_equipment_unlink',
            'perm_ticket_create', 'perm_ticket_write', 'perm_ticket_read', 'perm_ticket_unlink',
            'perm_amc_create', 'perm_amc_write', 'perm_amc_read', 'perm_amc_unlink',
            'perm_exhibition_create', 'perm_exhibition_write', 'perm_exhibition_read', 'perm_exhibition_unlink',
            'perm_lead_create', 'perm_lead_write', 'perm_lead_read', 'perm_lead_unlink',
            'perm_export', 'perm_log', 'perm_company', 'perm_view_unassigned'
        ]
        if any(k in vals for k in perm_keys):
            for job in self:
                users = self.env['res.users'].search([
                    ('crm_job_id', '=', job.id),
                    ('share', '=', False),
                ])
                users._apply_job_permissions(job)
            self.env.registry.clear_cache()
        return res

    @api.onchange('sub_department_ids', 'department_id')
    def _onchange_check_sub_departments(self):
        if self.sub_department_ids:
            ancestor_ids = set()
            if self.department_id:
                ancestor_ids.add(self.department_id.id)
                curr = self.department_id.parent_id
                while curr:
                    ancestor_ids.add(curr.id)
                    curr = curr.parent_id

            # Find all top-level departments (e.g. Management)
            top_level = self.env['hr.department'].search([('parent_id', '=', False)])
            for t in top_level:
                ancestor_ids.add(t.id)

            # Check if any forbidden department was picked
            invalid = self.sub_department_ids.filtered(lambda d: d.id in ancestor_ids)
            if invalid:
                invalid_names = ", ".join(invalid.mapped('name'))
                # Remove invalid from selection immediately
                self.sub_department_ids = self.sub_department_ids - invalid
                return {
                    'warning': {
                        'title': "Invalid Sub-Department Selection",
                        'message': f"Cannot select '{invalid_names}' as a managed sub-department!\n\nHierarchy flows downward only: top-level parent departments (like Management) or your own department cannot be managed as sub-departments."
                    }
                }


class HrDepartment(models.Model):
    _inherit = 'hr.department'
    company_id = fields.Many2one('res.company', string='Company', default=False)

    manager_user_id = fields.Many2one(
        'res.users',
        string='Department Head',
        domain="[('share', '=', False)]",
        help='The appointed manager or head of this department (e.g. Sales Manager).'
    )

    senior_manager_user_id = fields.Many2one(
        'res.users',
        string='Reporting Manager',
        domain="[('share', '=', False)]",
        help='The senior manager whom the department head reports to (e.g. Director, VP, CEO).'
    )

    voucher_manager_id = fields.Many2one(
        'res.users',
        string='Department Voucher Approver',
        domain="[('share', '=', False), ('id', 'not in', [1, 2])]",
        help='Designated manager who approves vouchers for employees in this department.'
    )

    voucher_approval_active = fields.Boolean(
        string='Voucher Approver Active',
        default=True,
        help='Toggle active status of this department voucher approver.'
    )

    available_voucher_approver_ids = fields.Many2many(
        'res.users',
        compute='_compute_available_voucher_approver_ids',
        string='Available Voucher Approvers'
    )

    @api.depends('manager_user_id')
    def _compute_available_voucher_approver_ids(self):
        all_users = self.env['res.users'].sudo().search([('share', '=', False)])
        for dept in self:
            dept.available_voucher_approver_ids = all_users

    extra_department_ids = fields.Many2many(
        'hr.department',
        'hr_department_extra_voucher_dept_rel',
        'department_id',
        'extra_dept_id',
        string='Extra Allowed Departments',
        domain="[('id', '!=', id)]",
        help='Additional departments this manager is authorized to approve vouchers for.'
    )

    @api.constrains('extra_department_ids')
    def _check_extra_department_ids_no_self(self):
        for dept in self:
            if dept.id in dept.extra_department_ids.ids:
                raise ValidationError(_("Department '%s' cannot select itself as an additional or sub-department.") % (dept.name or ''))


    member_user_ids = fields.One2many(
        'res.users',
        'crm_department_id',
        string='Department Members',
        domain="[('share', '=', False)]"
    )

    @api.model_create_multi
    def create(self, vals_list):
        departments = super().create(vals_list)
        for dept in departments:
            dept._sync_head_to_user()
            dept._sync_voucher_approver_to_members()
        return departments

    def write(self, vals):
        old_heads = {d.id: d.manager_user_id.id for d in self} if 'manager_user_id' in vals else {}
        old_approvers = {d.id: d.voucher_manager_id.id for d in self} if 'voucher_manager_id' in vals else {}

        res = super().write(vals)
        if 'manager_user_id' in vals or 'parent_id' in vals or any(k in vals for k in ('voucher_manager_id', 'voucher_approval_active', 'extra_department_ids')):
            for dept in self:
                dept._sync_head_to_user()

                # 1. Notify Department Head Assignment & Revocation (Both Sides)
                if 'manager_user_id' in vals:
                    new_head = dept.manager_user_id
                    new_head_id = new_head.id if new_head else False
                    old_head_id = old_heads.get(dept.id)
                    assigner = self.env.user

                    # Newly Appointed Head
                    if new_head_id and new_head_id != old_head_id and new_head_id != 1:
                        try:
                            # Appointed Person Side
                            self.env['crm.notification'].create_notification(
                                user=new_head,
                                title='Department Head Assigned',
                                summary=f"You have been appointed as the Department Head of {dept.name} by {assigner.name}.",
                                category='general',
                                sender=assigner,
                                res_model='hr.department',
                                res_id=dept.id,
                                record_ref_name=dept.name,
                            )
                            # Assigner Side
                            if assigner.id != new_head_id and assigner.id != 1:
                                self.env['crm.notification'].create_notification(
                                    user=assigner,
                                    title='Department Head Assigned',
                                    summary=f"You have successfully appointed {new_head.name} as the Department Head of {dept.name}.",
                                    category='general',
                                    sender=assigner,
                                    res_model='hr.department',
                                    res_id=dept.id,
                                    record_ref_name=dept.name,
                                )
                        except Exception:
                            pass

                        # Notify Department Members
                        all_dept_ids = dept.ids + dept.extra_department_ids.ids
                        members = self.env['res.users'].sudo().search([
                            '|', ('crm_department_id', 'in', all_dept_ids), ('employee_id.department_id', 'in', all_dept_ids),
                            ('id', 'not in', [1, new_head_id, assigner.id]), ('share', '=', False), ('active', '=', True)
                        ])
                        for m in members:
                            try:
                                self.env['crm.notification'].create_notification(
                                    user=m,
                                    title='New Department Head',
                                    summary=f"{new_head.name} has been appointed as the new Department Head of {dept.name} by {assigner.name}.",
                                    category='general',
                                    sender=assigner,
                                    res_model='hr.department',
                                    res_id=dept.id,
                                    record_ref_name=dept.name,
                                )
                            except Exception:
                                pass

                    # Revoked Department Head
                    if old_head_id and old_head_id != new_head_id and old_head_id != 1:
                        old_head = self.env['res.users'].browse(old_head_id)
                        if old_head.exists():
                            try:
                                # Revoked Person Side
                                self.env['crm.notification'].create_notification(
                                    user=old_head,
                                    title='Department Head Role Revoked',
                                    summary=f"Your role as Department Head of {dept.name} has been revoked by {assigner.name}.",
                                    category='general',
                                    sender=assigner,
                                    res_model='hr.department',
                                    res_id=dept.id,
                                    record_ref_name=dept.name,
                                )
                                # Assigner Side
                                if assigner.id != old_head_id and assigner.id != 1:
                                    self.env['crm.notification'].create_notification(
                                        user=assigner,
                                        title='Department Head Revoked',
                                        summary=f"You have revoked {old_head.name}'s role as Department Head of {dept.name}.",
                                        category='general',
                                        sender=assigner,
                                        res_model='hr.department',
                                        res_id=dept.id,
                                        record_ref_name=dept.name,
                                    )
                            except Exception:
                                pass

                # 2. Notify Department Voucher Approver Assignment & Revocation (Both Sides)
                if 'voucher_manager_id' in vals or 'voucher_approval_active' in vals:
                    new_app = dept.voucher_manager_id
                    new_app_id = new_app.id if (dept.voucher_approval_active and new_app) else False
                    old_app_id = old_approvers.get(dept.id)
                    assigner = self.env.user

                    # Newly Appointed Voucher Approver
                    if new_app_id and new_app_id != old_app_id and new_app_id != 1 and dept.voucher_approval_active:
                        try:
                            # Appointed Person Side
                            self.env['crm.notification'].create_notification(
                                user=new_app,
                                title='Department Voucher Approver Assigned',
                                summary=f"You have been designated as the Voucher Approver for {dept.name} by {assigner.name}. Employee vouchers from this department will now route to you for review and approval.",
                                category='voucher',
                                sender=assigner,
                                res_model='hr.department',
                                res_id=dept.id,
                                record_ref_name=dept.name,
                            )
                            # Assigner Side
                            if assigner.id != new_app_id and assigner.id != 1:
                                self.env['crm.notification'].create_notification(
                                    user=assigner,
                                    title='Voucher Approver Assigned',
                                    summary=f"You have successfully designated {new_app.name} as the Voucher Approver for {dept.name}.",
                                    category='voucher',
                                    sender=assigner,
                                    res_model='hr.department',
                                    res_id=dept.id,
                                    record_ref_name=dept.name,
                                )
                        except Exception:
                            pass

                        # Notify Department Members
                        all_dept_ids = dept.ids + dept.extra_department_ids.ids
                        members = self.env['res.users'].sudo().search([
                            '|', ('crm_department_id', 'in', all_dept_ids), ('employee_id.department_id', 'in', all_dept_ids),
                            ('id', 'not in', [1, new_app_id, assigner.id]), ('share', '=', False), ('active', '=', True)
                        ])
                        for m in members:
                            try:
                                self.env['crm.notification'].create_notification(
                                    user=m,
                                    title='Voucher Approver Updated',
                                    summary=f"Expense vouchers for {dept.name} will now route to {new_app.name} for review and approval (assigned by {assigner.name}).",
                                    category='voucher',
                                    sender=assigner,
                                    res_model='hr.department',
                                    res_id=dept.id,
                                    record_ref_name=dept.name,
                                )
                            except Exception:
                                pass

                    # Revoked Voucher Approver
                    if old_app_id and old_app_id != new_app_id and old_app_id != 1:
                        old_app = self.env['res.users'].browse(old_app_id)
                        if old_app.exists():
                            try:
                                # Revoked Person Side
                                self.env['crm.notification'].create_notification(
                                    user=old_app,
                                    title='Department Voucher Approver Revoked',
                                    summary=f"Your role as Voucher Approver for {dept.name} has been revoked by {assigner.name}.",
                                    category='voucher',
                                    sender=assigner,
                                    res_model='hr.department',
                                    res_id=dept.id,
                                    record_ref_name=dept.name,
                                )
                                # Assigner Side
                                if assigner.id != old_app_id and assigner.id != 1:
                                    self.env['crm.notification'].create_notification(
                                        user=assigner,
                                        title='Voucher Approver Revoked',
                                        summary=f"You have revoked {old_app.name}'s role as Voucher Approver for {dept.name}.",
                                        category='voucher',
                                        sender=assigner,
                                        res_model='hr.department',
                                        res_id=dept.id,
                                        record_ref_name=dept.name,
                                    )
                            except Exception:
                                pass
                                pass

            dept._sync_voucher_approver_to_members()
        return res

    def _sync_voucher_approver_to_members(self):
        """Syncs voucher approver to member employees.
        Administrator is never a department voucher approver.
        1. If Department has active voucher_manager_id (non-admin), that manager approves.
        2. If active but voucher_manager_id is unset or Administrator, auto-default to Department Head (manager_user_id -> Anurag).
        3. Fallback to employee's direct manager (crm_manager_id -> Anurag).
        """
        all_companies = self.env['res.company'].sudo().search([])
        global_mgr = all_companies.mapped('crm_authorized_expense_manager_ids').filtered(lambda u: u.active and u.id not in (1, 2))[:1]
        admin_user = self.env.ref('base.user_admin', raise_if_not_found=False) or self.env['res.users'].sudo().search([('id', '=', 2)], limit=1)
        fallback_mgr = global_mgr or admin_user
        for dept in self:
            if dept.voucher_approval_active and (not dept.voucher_manager_id or dept.voucher_manager_id.id in (1, 2)):
                if dept.manager_user_id and dept.manager_user_id.id not in (1, 2):
                    dept.sudo().with_context(skip_sync=True).write({'voucher_manager_id': dept.manager_user_id.id})

            dept_mgr = dept.voucher_manager_id if (dept.voucher_approval_active and dept.voucher_manager_id and dept.voucher_manager_id.id not in (1, 2)) else (dept.manager_user_id if dept.voucher_approval_active and dept.manager_user_id and dept.manager_user_id.id not in (1, 2) else False)
            all_dept_ids = dept.ids + dept.extra_department_ids.ids
            users = self.env['res.users'].sudo().search([
                '|',
                ('crm_department_id', 'in', all_dept_ids),
                ('employee_id.department_id', 'in', all_dept_ids),
                ('id', 'not in', [1, 2]),
                ('share', '=', False),
            ])
            for u in users:
                if dept_mgr and u.id != dept_mgr.id:
                    mgr_for_u = dept_mgr
                elif u.crm_manager_id and u.crm_manager_id.active and u.crm_manager_id.id not in (1, 2) and u.id != u.crm_manager_id.id:
                    mgr_for_u = u.crm_manager_id
                else:
                    mgr_for_u = fallback_mgr
                if u.crm_expense_manager_id != mgr_for_u:
                    u.with_context(skip_sync=True).sudo().write({
                        'crm_expense_manager_id': mgr_for_u.id if mgr_for_u else False
                    })
                # Auto-sync open vouchers to the new approver whenever department manager changes
                if mgr_for_u and mgr_for_u.id not in (1, 2):
                    open_vouchers = self.env['service.ticket.voucher.batch'].sudo().search([
                        ('user_id', '=', u.id),
                        ('status', 'in', ('draft', 'submitted')),
                        ('expense_manager_id', '!=', mgr_for_u.id),
                    ])
                    if open_vouchers:
                        open_vouchers.write({'expense_manager_id': mgr_for_u.id})
                    open_lines = self.env['service.ticket.voucher.line'].sudo().search([
                        ('user_id', '=', u.id),
                        ('status', 'in', ('draft', 'submitted')),
                        ('expense_manager_id', '!=', mgr_for_u.id),
                    ])
                    if open_lines:
                        open_lines.write({'expense_manager_id': mgr_for_u.id})
            if dept_mgr:
                mgr_user = dept_mgr.sudo()
                managed_depts = self.env['hr.department'].sudo().search([
                    ('voucher_approval_active', '=', True),
                    '|',
                    ('manager_user_id', '=', mgr_user.id),
                    ('voucher_manager_id', '=', mgr_user.id),
                ]) | dept.extra_department_ids
                if set(mgr_user.crm_voucher_department_ids.ids) != set(managed_depts.ids):
                    mgr_user.with_context(skip_sync=True).sudo().write({
                        'crm_voucher_department_ids': [(6, 0, managed_depts.ids)]
                    })

    def _sync_head_to_user(self):
        if not self.manager_user_id:
            return
        user = self.manager_user_id.sudo()
        
        # Auto-link standard hr.department manager_id (Employee) if empty
        if not self.manager_id:
            emp = self.env['hr.employee'].sudo().search([('user_id', '=', user.id)], limit=1)
            if emp:
                self.sudo().write({'manager_id': emp.id})

        # Find the Manager role for this department
        mgr_job = self.env['hr.job'].search([
            ('department_id', '=', self.id),
            ('is_manager_role', '=', True)
        ], limit=1)
        
        # Determine senior manager (e.g. Administrator from Parent Dept)
        senior_mgr_id = False
        if mgr_job and mgr_job.default_manager_id:
            senior_mgr_id = mgr_job.default_manager_id.id
        elif self.parent_id and self.parent_id.manager_user_id:
            senior_mgr_id = self.parent_id.manager_user_id.id

        user_vals = {
            'crm_department_id': self.id,
        }
        if mgr_job:
            user_vals['crm_job_id'] = mgr_job.id
        if senior_mgr_id and senior_mgr_id != user.id:
            user_vals['crm_manager_id'] = senior_mgr_id

        user.with_context(skip_sync=True).write(user_vals)
        if mgr_job:
            user._apply_job_permissions(mgr_job)

        # Also sync to linked hr.employee record so both Employee profile and User profile match!
        emp = self.env['hr.employee'].sudo().search([('user_id', '=', user.id)], limit=1)
        if emp:
            emp_vals = {'department_id': self.id}
            if mgr_job:
                emp_vals['job_id'] = mgr_job.id
            if senior_mgr_id:
                senior_emp = self.env['hr.employee'].sudo().search([('user_id', '=', senior_mgr_id)], limit=1)
                if senior_emp:
                    emp_vals['parent_id'] = senior_emp.id
            emp.with_context(skip_sync=True).sudo().write(emp_vals)

    @api.onchange('manager_user_id')
    def _onchange_manager_user_id(self):
        """Sync manager_user_id to standard hr.employee manager_id if employee exists."""
        if self.manager_user_id:
            emp = self.env['hr.employee'].sudo().search([('user_id', '=', self.manager_user_id.id)], limit=1)
            if emp:
                self.manager_id = emp.id
        else:
            self.manager_id = False

    @api.onchange('manager_id')
    def _onchange_manager_id_sync_user(self):
        """Sync standard hr.department manager_id to manager_user_id."""
        if self.manager_id and self.manager_id.user_id:
            self.manager_user_id = self.manager_id.user_id.id

    def _compute_total_employee(self):
        super()._compute_total_employee()
        for department in self:
            # Gather all users assigned to this department
            users = self.env['res.users'].sudo().search([
                ('crm_department_id', '=', department.id),
                ('share', '=', False)
            ])
            user_ids = set(users.ids)
            # Include Department Head if appointed
            if department.manager_user_id:
                user_ids.add(department.manager_user_id.id)
            if department.manager_id and department.manager_id.user_id:
                user_ids.add(department.manager_id.user_id.id)
            
            # The count should be at least the unique count of users + employees
            department.total_employee = max(department.total_employee, len(user_ids))

    department_hierarchy_html = fields.Html(
        string='Department Hierarchy',
        compute='_compute_department_hierarchy_html',
        help='Visual hierarchy tree of departments.'
    )

    def _compute_department_hierarchy_html(self):
        all_depts = self.search([])
        for dept in self:
            top_depts = all_depts.filtered(lambda d: not d.parent_id)
            root = top_depts[0] if top_depts else (dept.parent_id or dept)

            def render_node(node, current_id, is_child=False):
                is_active = (node.id == current_id)
                name_style = "font-weight: 700; color: #1e3a8a; background: #e0f2fe; padding: 0.2rem 0.55rem; border-radius: 0.35rem; border-left: 3px solid #0284c7; white-space: nowrap; display: inline-block;" if is_active else "color: #212529; font-weight: 400; font-size: 0.875rem; white-space: nowrap; padding: 0.2rem 0.55rem; display: inline-block;"
                
                connector = '<span style="position: absolute; left: -1.25rem; top: -0.45rem; width: 0.95rem; height: 1.35rem; border-left: 1.5px solid #6c757d; border-bottom: 1.5px solid #6c757d; display: inline-block;"></span>' if is_child else ''
                badge_style = "background-color: #dee2e6; color: #212529; border-radius: 50rem; min-width: 1.75rem; height: 1.45rem; display: inline-flex; align-items: center; justify-content: center; font-size: 0.78rem; font-weight: 600; padding: 0 0.45rem; margin-left: auto;"

                html = f'''
                    <div style="position: relative; margin: 0.55rem 0;">
                        {connector}
                        <div style="display: flex; align-items: center; justify-content: space-between; width: 100%; min-height: 1.75rem;">
                            <span style="{name_style}">{node.name or "Untitled"}</span>
                            <span style="{badge_style}">{node.total_employee}</span>
                        </div>
                '''

                children = all_depts.filtered(lambda d: d.parent_id.id == node.id and d.id != node.id)
                if children:
                    html += '<div style="position: relative; margin-left: 1.5rem; padding-left: 1.15rem; border-left: 1.5px solid #6c757d;">'
                    for idx, child in enumerate(children):
                        is_last_child = (idx == len(children) - 1)
                        bottom_mask = '<span style="position: absolute; left: -1.15rem; top: 0.95rem; bottom: -0.55rem; width: 3px; background: #ffffff; margin-left: -2px;"></span>' if is_last_child else ''
                        child_connector = '<span style="position: absolute; left: -1.15rem; top: 0.95rem; width: 1.05rem; height: 1.5px; background: #6c757d; display: inline-block;"></span>'
                        child_is_active = (child.id == current_id)
                        child_name_style = "font-weight: 700; color: #1e3a8a; background: #e0f2fe; padding: 0.2rem 0.55rem; border-radius: 0.35rem; border-left: 3px solid #0284c7; white-space: nowrap; display: inline-block;" if child_is_active else "color: #212529; font-weight: 400; font-size: 0.875rem; white-space: nowrap; padding: 0.2rem 0.55rem; display: inline-block;"
                        
                        html += f'''
                            <div style="position: relative; margin: 0.55rem 0;">
                                {bottom_mask}
                                {child_connector}
                                <div style="display: flex; align-items: center; justify-content: space-between; width: 100%; min-height: 1.75rem;">
                                    <span style="{child_name_style}">{child.name or "Untitled"}</span>
                                    <span style="{badge_style}">{child.total_employee}</span>
                                </div>
                        '''
                        sub_children = all_depts.filtered(lambda d: d.parent_id.id == child.id and d.id != child.id)
                        if sub_children:
                            html += '<div style="position: relative; margin-left: 1.5rem; padding-left: 1.15rem; border-left: 1.5px solid #6c757d;">'
                            for s_idx, sc in enumerate(sub_children):
                                is_last_sub = (s_idx == len(sub_children) - 1)
                                sub_bottom_mask = '<span style="position: absolute; left: -1.15rem; top: 0.95rem; bottom: -0.55rem; width: 3px; background: #ffffff; margin-left: -2px;"></span>' if is_last_sub else ''
                                sc_connector = '<span style="position: absolute; left: -1.15rem; top: 0.95rem; width: 1.05rem; height: 1.5px; background: #6c757d; display: inline-block;"></span>'
                                sc_is_active = (sc.id == current_id)
                                sc_name_style = "font-weight: 700; color: #1e3a8a; background: #e0f2fe; padding: 0.2rem 0.55rem; border-radius: 0.35rem; border-left: 3px solid #0284c7; white-space: nowrap; display: inline-block;" if sc_is_active else "color: #212529; font-weight: 400; font-size: 0.875rem; white-space: nowrap; padding: 0.2rem 0.55rem; display: inline-block;"
                                html += f'''
                                    <div style="position: relative; margin: 0.55rem 0;">
                                        {sub_bottom_mask}
                                        {sc_connector}
                                        <div style="display: flex; align-items: center; justify-content: space-between; width: 100%; min-height: 1.75rem;">
                                            <span style="{sc_name_style}">{sc.name or "Untitled"}</span>
                                            <span style="{badge_style}">{sc.total_employee}</span>
                                        </div>
                                    </div>
                                '''
                            html += '</div>'
                        html += '</div>'
                    html += '</div>'
                html += '</div>'
                return html

            tree_html = render_node(root, dept.id, is_child=False)
            dept.department_hierarchy_html = f'''
                <div style="width: 100%; max-width: clamp(18rem, 28vw, 32rem); display: block; font-family: inherit; padding: 0.25rem 0 1rem 0;">
                    {tree_html}
                </div>
            '''

    def name_get(self):
        """Display only the department's own name (e.g. 'Sales') rather than the full parent path."""
        result = []
        for dept in self:
            result.append((dept.id, dept.name or ''))
        return result

    @api.depends('name')
    def _compute_display_name(self):
        """Display_name override to prevent long slash-separated paths."""
        for dept in self:
            dept.display_name = dept.name or ''


class CrmUserAccessControlWizard(models.TransientModel):
    _name = 'crm.user.access.control.wizard'
    _description = 'User Custom Access Control'

    user_id = fields.Many2one('res.users', string='Employee / User', required=True, readonly=True)
    user_name = fields.Char(related='user_id.name', readonly=True)
    user_login = fields.Char(related='user_id.login', readonly=True)
    crm_job_id = fields.Many2one(related='user_id.crm_job_id', readonly=True, string='Job Position / Role')

    # Record Access & Visibility
    perm_lead_quote = fields.Selection([
        ('none', 'No'),
        ('own', 'User: Own Documents Only'),
        ('subordinates', 'Manager: Assigned Team Only'),
        ('department', 'Department: All Department & Sub-Dept Records'),
        ('all', 'All: All Company Records'),
    ], string='Lead & Quotation', default='own')

    perm_equipment = fields.Selection([
        ('none', 'No'),
        ('own', 'User: Own Documents Only'),
        ('subordinates', 'Manager: Assigned Team Only'),
        ('department', 'Department: All Department & Sub-Dept Records'),
        ('all', 'All: All Company Records'),
    ], string='Equipment Master', default='own')

    perm_service_ticket = fields.Selection([
        ('none', 'No'),
        ('own', 'User: Own Documents Only'),
        ('subordinates', 'Manager: Assigned Team Only'),
        ('department', 'Department: All Department & Sub-Dept Records'),
        ('all', 'All: All Company Records'),
    ], string='Service Ticket', default='own')

    perm_amc = fields.Selection([
        ('none', 'No'),
        ('own', 'User: Own Documents Only'),
        ('subordinates', 'Manager: Assigned Team Only'),
        ('department', 'Department: All Department & Sub-Dept Records'),
        ('all', 'All: All Company Records'),
    ], string='AMC Contract', default='own')

    # Master Data Operations
    perm_master_select_all = fields.Boolean(string='Select All Masters', default=False)

    perm_customer_all = fields.Boolean(string='Customer Master (All)', default=False)
    perm_customer_create = fields.Boolean(string='Create Customer', default=False)
    perm_customer_write = fields.Boolean(string='Update Customer', default=False)
    perm_customer_read = fields.Boolean(string='View Customer', default=False)
    perm_customer_unlink = fields.Boolean(string='Delete Customer', default=False)

    perm_equipment_all = fields.Boolean(string='Equipment Master (All)', default=False)
    perm_equipment_create = fields.Boolean(string='Create Equipment', default=False)
    perm_equipment_write = fields.Boolean(string='Update Equipment', default=False)
    perm_equipment_read = fields.Boolean(string='View Equipment', default=False)
    perm_equipment_unlink = fields.Boolean(string='Delete Equipment', default=False)

    perm_ticket_all = fields.Boolean(string='Service Ticket (All)', default=False)
    perm_ticket_create = fields.Boolean(string='Create Ticket', default=False)
    perm_ticket_write = fields.Boolean(string='Update Ticket', default=False)
    perm_ticket_read = fields.Boolean(string='View Ticket', default=False)
    perm_ticket_unlink = fields.Boolean(string='Delete Ticket', default=False)

    perm_amc_all = fields.Boolean(string='AMC Contract (All)', default=False)
    perm_amc_create = fields.Boolean(string='Create AMC', default=False)
    perm_amc_write = fields.Boolean(string='Update AMC', default=False)
    perm_amc_read = fields.Boolean(string='View AMC', default=False)
    perm_amc_unlink = fields.Boolean(string='Delete AMC', default=False)

    perm_product_all = fields.Boolean(string='Product (All)', default=False)
    perm_product_create = fields.Boolean(string='Create Product', default=False)
    perm_product_write = fields.Boolean(string='Update Product', default=False)
    perm_product_read = fields.Boolean(string='View Product', default=False)
    perm_product_unlink = fields.Boolean(string='Delete Product', default=False)

    perm_product_stock = fields.Selection([
        ('none', 'No'),
        ('own', 'User: Own Documents Only'),
        ('subordinates', 'Manager: Assigned Team Only'),
        ('department', 'Department: All Department & Sub-Dept Records'),
        ('all', 'All: All Company Records'),
    ], string='Product Stock', default='none')

    perm_product_stock_all = fields.Boolean(string='Product Stock (All)', default=False)
    perm_product_stock_create = fields.Boolean(string='Create Product Stock', default=False)
    perm_product_stock_write = fields.Boolean(string='Update Product Stock', default=False)
    perm_product_stock_read = fields.Boolean(string='View Product Stock', default=False)
    perm_product_stock_unlink = fields.Boolean(string='Delete Product Stock', default=False)

    perm_exhibition_all = fields.Boolean(string='Exhibition Database (All)', default=False)
    perm_exhibition_create = fields.Boolean(string='Create Exhibition Contact', default=False)
    perm_exhibition_write = fields.Boolean(string='Update Exhibition Contact', default=False)
    perm_exhibition_read = fields.Boolean(string='View Exhibition Contact', default=False)
    perm_exhibition_unlink = fields.Boolean(string='Delete Exhibition Contact', default=False)

    perm_lead_all = fields.Boolean(string='Lead & Quotation (All)', default=False)
    perm_lead_create = fields.Boolean(string='Create Lead & Quote', default=False)
    perm_lead_write = fields.Boolean(string='Update Lead & Quote', default=False)
    perm_lead_read = fields.Boolean(string='View Lead & Quote', default=False)
    perm_lead_unlink = fields.Boolean(string='Delete Lead & Quote', default=False)

    # System Actions & Export
    perm_export = fields.Selection([('none', 'No'), ('export', 'Yes')], string='Excel Export', default='none')
    perm_log = fields.Selection([('none', 'No'), ('log', 'Yes')], string='Log View', default='none')
    perm_company = fields.Selection([('none', 'No'), ('create', 'Yes')], string='Company Creation', default='none')
    perm_view_unassigned = fields.Boolean(string='Allow Viewing Unassigned Records', default=False)

    @api.onchange('perm_master_select_all')
    def _onchange_perm_master_select_all(self):
        v = self.perm_master_select_all
        for prefix in ['customer', 'equipment', 'ticket', 'amc', 'product', 'exhibition', 'lead']:
            setattr(self, f'perm_{prefix}_all', v)
            setattr(self, f'perm_{prefix}_create', v)
            setattr(self, f'perm_{prefix}_write', v)
            setattr(self, f'perm_{prefix}_read', v)
            setattr(self, f'perm_{prefix}_unlink', v)

    @api.onchange('perm_customer_all')
    def _onchange_perm_customer_all(self):
        val = self.perm_customer_all
        if not val and not (self.perm_customer_create and self.perm_customer_write and self.perm_customer_read and self.perm_customer_unlink):
            return
        self.perm_customer_create = self.perm_customer_write = self.perm_customer_read = self.perm_customer_unlink = val

    @api.onchange('perm_equipment_all')
    def _onchange_perm_equipment_all(self):
        val = self.perm_equipment_all
        if not val and not (self.perm_equipment_create and self.perm_equipment_write and self.perm_equipment_read and self.perm_equipment_unlink):
            return
        self.perm_equipment_create = self.perm_equipment_write = self.perm_equipment_read = self.perm_equipment_unlink = val

    @api.onchange('perm_ticket_all')
    def _onchange_perm_ticket_all(self):
        val = self.perm_ticket_all
        if not val and not (self.perm_ticket_create and self.perm_ticket_write and self.perm_ticket_read and self.perm_ticket_unlink):
            return
        self.perm_ticket_create = self.perm_ticket_write = self.perm_ticket_read = self.perm_ticket_unlink = val

    @api.onchange('perm_amc_all')
    def _onchange_perm_amc_all(self):
        val = self.perm_amc_all
        if not val and not (self.perm_amc_create and self.perm_amc_write and self.perm_amc_read and self.perm_amc_unlink):
            return
        self.perm_amc_create = self.perm_amc_write = self.perm_amc_read = self.perm_amc_unlink = val

    @api.onchange('perm_product_all')
    def _onchange_perm_product_all(self):
        val = self.perm_product_all
        if not val and not (self.perm_product_create and self.perm_product_write and self.perm_product_read and self.perm_product_unlink):
            return
        self.perm_product_create = self.perm_product_write = self.perm_product_read = self.perm_product_unlink = val

    @api.onchange('perm_product_stock_all')
    def _onchange_perm_product_stock_all(self):
        val = self.perm_product_stock_all
        if not val and not (self.perm_product_stock_create and self.perm_product_stock_write and self.perm_product_stock_read and self.perm_product_stock_unlink):
            return
        self.perm_product_stock_create = self.perm_product_stock_write = self.perm_product_stock_read = self.perm_product_stock_unlink = val

    @api.onchange('perm_exhibition_all')
    def _onchange_perm_exhibition_all(self):
        val = self.perm_exhibition_all
        if not val and not (self.perm_exhibition_create and self.perm_exhibition_write and self.perm_exhibition_read and self.perm_exhibition_unlink):
            return
        self.perm_exhibition_create = self.perm_exhibition_write = self.perm_exhibition_read = self.perm_exhibition_unlink = val

    @api.onchange('perm_lead_all')
    def _onchange_perm_lead_all(self):
        val = self.perm_lead_all
        if not val and not (self.perm_lead_create and self.perm_lead_write and self.perm_lead_read and self.perm_lead_unlink):
            return
        self.perm_lead_create = self.perm_lead_write = self.perm_lead_read = self.perm_lead_unlink = val

    @api.onchange(
        'perm_customer_create', 'perm_customer_write', 'perm_customer_read', 'perm_customer_unlink',
        'perm_equipment_create', 'perm_equipment_write', 'perm_equipment_read', 'perm_equipment_unlink',
        'perm_ticket_create', 'perm_ticket_write', 'perm_ticket_read', 'perm_ticket_unlink',
        'perm_amc_create', 'perm_amc_write', 'perm_amc_read', 'perm_amc_unlink',
        'perm_product_create', 'perm_product_write', 'perm_product_read', 'perm_product_unlink',
        'perm_product_stock_create', 'perm_product_stock_write', 'perm_product_stock_read', 'perm_product_stock_unlink',
        'perm_exhibition_create', 'perm_exhibition_write', 'perm_exhibition_read', 'perm_exhibition_unlink',
        'perm_lead_create', 'perm_lead_write', 'perm_lead_read', 'perm_lead_unlink',
    )

    def _onchange_perm_crud_items(self):
        self.perm_customer_all = bool(self.perm_customer_create and self.perm_customer_write and self.perm_customer_read and self.perm_customer_unlink)
        self.perm_equipment_all = bool(self.perm_equipment_create and self.perm_equipment_write and self.perm_equipment_read and self.perm_equipment_unlink)
        self.perm_ticket_all = bool(self.perm_ticket_create and self.perm_ticket_write and self.perm_ticket_read and self.perm_ticket_unlink)
        self.perm_amc_all = bool(self.perm_amc_create and self.perm_amc_write and self.perm_amc_read and self.perm_amc_unlink)
        self.perm_product_all = bool(self.perm_product_create and self.perm_product_write and self.perm_product_read and self.perm_product_unlink)
        self.perm_product_stock_all = bool(self.perm_product_stock_create and self.perm_product_stock_write and self.perm_product_stock_read and self.perm_product_stock_unlink)
        self.perm_exhibition_all = bool(self.perm_exhibition_create and self.perm_exhibition_write and self.perm_exhibition_read and self.perm_exhibition_unlink)
        self.perm_lead_all = bool(self.perm_lead_create and self.perm_lead_write and self.perm_lead_read and self.perm_lead_unlink)

    def action_save_and_apply(self):
        self.ensure_one()
        user = self.user_id
        vals = {
            'perm_lead_quote': self.perm_lead_quote,
            'perm_equipment': self.perm_equipment,
            'perm_product_stock': self.perm_product_stock,
            'perm_service_ticket': self.perm_service_ticket,
            'perm_amc': self.perm_amc,
            'perm_customer_create': self.perm_customer_create,
            'perm_customer_write': self.perm_customer_write,
            'perm_customer_read': self.perm_customer_read,
            'perm_customer_unlink': self.perm_customer_unlink,
            'perm_equipment_create': self.perm_equipment_create,
            'perm_equipment_write': self.perm_equipment_write,
            'perm_equipment_read': self.perm_equipment_read,
            'perm_equipment_unlink': self.perm_equipment_unlink,
            'perm_ticket_create': self.perm_ticket_create,
            'perm_ticket_write': self.perm_ticket_write,
            'perm_ticket_read': self.perm_ticket_read,
            'perm_ticket_unlink': self.perm_ticket_unlink,
            'perm_amc_create': self.perm_amc_create,
            'perm_amc_write': self.perm_amc_write,
            'perm_amc_read': self.perm_amc_read,
            'perm_amc_unlink': self.perm_amc_unlink,
            'perm_product_create': self.perm_product_create,
            'perm_product_write': self.perm_product_write,
            'perm_product_read': self.perm_product_read,
            'perm_product_unlink': self.perm_product_unlink,
            'perm_product_stock_create': self.perm_product_stock_create,
            'perm_product_stock_write': self.perm_product_stock_write,
            'perm_product_stock_read': self.perm_product_stock_read,
            'perm_product_stock_unlink': self.perm_product_stock_unlink,
            'perm_exhibition_create': self.perm_exhibition_create,
            'perm_exhibition_write': self.perm_exhibition_write,
            'perm_exhibition_read': self.perm_exhibition_read,
            'perm_exhibition_unlink': self.perm_exhibition_unlink,
            'perm_lead_create': self.perm_lead_create,
            'perm_lead_write': self.perm_lead_write,
            'perm_lead_read': self.perm_lead_read,
            'perm_lead_unlink': self.perm_lead_unlink,
            'perm_export': self.perm_export,
            'perm_log': self.perm_log,
            'perm_company': self.perm_company,
            'perm_view_unassigned': self.perm_view_unassigned,
            'custom_perm_override': True,
        }
        user.sudo().with_context(skip_sync=True).write(vals)
        self.env.registry.clear_cache()

        # Sales and Export groups sync
        sales_grp = self.env.ref('sales_team.group_sale_salesman', raise_if_not_found=False)
        if sales_grp:
            if self.perm_lead_quote in ('own', 'subordinates', 'department', 'all', 'admin'):
                sales_grp.sudo().write({'user_ids': [(4, user.id)]})
        export_grp = self.env.ref('base.group_allow_export', raise_if_not_found=False)
        if export_grp:
            if self.perm_export == 'export':
                export_grp.sudo().write({'user_ids': [(4, user.id)]})
            else:
                export_grp.sudo().write({'user_ids': [(3, user.id)]})

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Custom Access Saved'),
                'message': _('Custom permissions for %s saved and applied successfully.') % (user.name or ''),
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.act_window_close'},
            }
        }

class CrmUserHierarchyWizard(models.TransientModel):
    _name = 'crm.user.hierarchy.wizard'
    _description = 'User Reporting Hierarchy Wizard'

    user_id = fields.Many2one('res.users', string='Employee / User', required=True, readonly=True)
    hierarchy_html = fields.Html(string='Reporting Hierarchy', compute='_compute_hierarchy_html', sanitize=False)

    def _compute_hierarchy_html(self):
        for rec in self:
            u = rec.user_id
            if not u:
                rec.hierarchy_html = '<div class="p-3 text-muted">No user selected.</div>'
                continue

            # Build manager chain up to top
            managers = []
            curr = u.crm_manager_id
            visited = {u.id}
            while curr and curr.id not in visited:
                managers.insert(0, curr)
                visited.add(curr.id)
                curr = curr.crm_manager_id

            # Subordinates down
            subordinates = u.crm_subordinate_ids.filtered(lambda s: not s.share and s.active)

            html = ['<div class="d-flex flex-column align-items-center py-3" style="gap: 12px; font-family: inherit;">']

            # Render managers
            for mgr in managers:
                mgr_job = mgr.crm_job_id.name if mgr.crm_job_id else 'Manager'
                mgr_dept = mgr.crm_department_id.name if mgr.crm_department_id else ''
                html.append(f'''
                    <div class="card shadow-sm border p-2 text-center" style="width: 260px; background: #f8fafc; border-radius: 8px;">
                        <div class="fw-bold text-secondary small text-uppercase" style="font-size: 10px;">Manager</div>
                        <div class="fw-bold text-dark">{mgr.name or mgr.login}</div>
                        <div class="text-muted small">{mgr_job}{(' · ' + mgr_dept) if mgr_dept else ''}</div>
                    </div>
                    <div style="width: 2px; height: 16px; background: #cbd5e1;"></div>
                ''')

            # Render current user (highlighted)
            u_job = u.crm_job_id.name if u.crm_job_id else 'Job Position'
            u_dept = u.crm_department_id.name if u.crm_department_id else ''
            html.append(f'''
                <div class="card shadow border-primary p-3 text-center" style="width: 280px; background: #eff6ff; border: 2px solid #3b82f6 !important; border-radius: 8px;">
                    <div class="badge bg-primary mb-1 align-self-center px-2 py-1" style="font-size: 11px;">Current Employee</div>
                    <div class="fw-bold text-primary fs-6">{u.name or u.login}</div>
                    <div class="text-muted small">{u.login or ''}</div>
                    <div class="fw-semibold text-dark small mt-1">{u_job}{(' · ' + u_dept) if u_dept else ''}</div>
                </div>
            ''')

            # Render subordinates
            if subordinates:
                html.append('<div style="width: 2px; height: 16px; background: #cbd5e1;"></div>')
                html.append(f'<div class="fw-bold text-muted small text-uppercase mt-1" style="font-size: 10px;">Direct Reports ({len(subordinates)})</div>')
                html.append('<div class="d-flex flex-wrap justify-content-center gap-2 mt-1" style="max-width: 600px;">')
                for sub in subordinates:
                    sub_job = sub.crm_job_id.name if sub.crm_job_id else 'Employee'
                    html.append(f'''
                        <div class="card shadow-sm border p-2 text-center" style="width: 180px; background: #ffffff; border-radius: 6px;">
                            <div class="fw-bold text-dark small text-truncate">{sub.name or sub.login}</div>
                            <div class="text-muted" style="font-size: 11px;">{sub_job}</div>
                        </div>
                    ''')
                html.append('</div>')
            else:
                html.append('<div class="text-muted small mt-2"><em>No direct subordinates assigned.</em></div>')

            html.append('</div>')
            rec.hierarchy_html = "".join(html)

    @api.constrains('email')
    def _check_unique_email(self):
        for user in self:
            if user.email and user.email.strip():
                clean_email = user.email.strip().lower()
                existing = self.sudo().search([
                    ('id', '!=', user.id),
                    ('email', '=ilike', clean_email),
                    ('active', 'in', [True, False]),
                ], limit=1)
                if existing:
                    raise ValidationError(_(
                        "The email '%s' is already in use by another user/employee (%s). "
                        "Every employee/user must have a unique email address."
                    ) % (user.email, existing.name or existing.login))


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    @api.constrains('work_email')
    def _check_unique_work_email(self):
        for emp in self:
            if emp.work_email and emp.work_email.strip():
                clean_email = emp.work_email.strip().lower()
                existing = self.sudo().search([
                    ('id', '!=', emp.id),
                    ('work_email', '=ilike', clean_email),
                    ('active', 'in', [True, False]),
                ], limit=1)
                if existing:
                    raise ValidationError(_(
                        "The work email '%s' is already in use by another employee (%s). "
                        "Every employee must have a unique email address."
                    ) % (emp.work_email, existing.name))
