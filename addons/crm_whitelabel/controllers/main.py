from odoo import http, fields
from datetime import timedelta
from odoo.http import request, root
from odoo.addons.web.controllers.home import Home

SESSION_1_YEAR = 365 * 24 * 60 * 60

if hasattr(http, 'SESSION_LIFETIME'):
    http.SESSION_LIFETIME = SESSION_1_YEAR

if hasattr(root, 'session_store') and root.session_store:
    root.session_store.session_timeout = SESSION_1_YEAR

class CrmWhitelabelController(http.Controller):
    @http.route(['/favicon.ico'], type='http', auth='public', website=True, sitemap=False, readonly=True)
    def favicon(self, **kw):
        return request.redirect('/web/static/img/favicon.ico', code=301)
 
    @http.route('/crm/dashboard-preview', type='http', auth='public', website=False)
    def dashboard_preview(self, **kw):
        return request.render('crm_whitelabel.dashboard_preview_template', {})

    @http.route('/crm/analytics', type='http', auth='user', website=False)
    def crm_analytics(self, **kw):
        action = request.env.ref('crm_whitelabel.action_crm_analytics_dashboard', raise_if_not_found=False)
        action_id = action.id if action else ''
        return request.redirect(f'/web#action={action_id}')

    @http.route('/crm/user/get_profile', type='jsonrpc', auth='user')
    def get_user_profile(self, user_id=None, **kw):
        try:
            target_uid = int(user_id) if user_id else (int(kw.get('user_id')) if kw.get('user_id') else request.env.user.id)
            user = request.env['res.users'].sudo().browse(target_uid)
            if not user.exists():
                user = request.env.user.sudo()

            partner = user.partner_id.sudo() if user.partner_id else False
            
            # Find linked employee directly by user_id or employee_id
            emp = request.env['hr.employee'].sudo().search([('user_id', '=', user.id)], limit=1)
            if not emp and getattr(user, 'employee_id', None) and user.employee_id:
                emp = user.employee_id.sudo()

            img_str = False
            if user.image_128:
                try:
                    img_val = user.image_128
                    if isinstance(img_val, bytes):
                        img_str = img_val.decode('ascii')
                    elif isinstance(img_val, str):
                        img_str = img_val
                except Exception:
                    img_str = False

            email_val = (partner and partner.email) or user.email or (emp and emp.work_email) or ''
            phone_val = (partner and partner.phone) or getattr(user, 'phone', None) or (emp and emp.work_phone) or ''
            mobile_val = (partner and partner.mobile) or getattr(user, 'mobile', None) or (emp and emp.mobile_phone) or ''

            # 1. Job Position / Role
            job_title = ''
            if getattr(user, 'crm_job_id', None) and user.crm_job_id:
                job_title = user.crm_job_id.name or ''
            elif emp and getattr(emp, 'job_id', None) and emp.job_id:
                job_title = emp.job_id.name or ''
            elif emp and getattr(emp, 'job_title', None) and emp.job_title:
                job_title = emp.job_title or ''

            # 2. Department
            department = ''
            if getattr(user, 'crm_department_id', None) and user.crm_department_id:
                department = user.crm_department_id.name or ''
            elif emp and getattr(emp, 'department_id', None) and emp.department_id:
                department = emp.department_id.name or ''

            # 3. Reports To (Manager)
            manager = ''
            if getattr(user, 'crm_manager_id', None) and user.crm_manager_id:
                manager = user.crm_manager_id.name or ''
            elif emp and getattr(emp, 'parent_id', None) and emp.parent_id:
                manager = emp.parent_id.name or ''

            # 4. Expense / Voucher Approver
            expense_manager = ''
            try:
                approver = request.env['service.ticket'].sudo()._get_voucher_approver_for_employee(user)
                if approver:
                    expense_manager = approver.name or ''
            except Exception:
                pass
            if not expense_manager and getattr(user, 'crm_expense_manager_id', None) and user.crm_expense_manager_id:
                expense_manager = user.crm_expense_manager_id.name or ''

            return {
                'id': user.id,
                'name': user.name or (partner and partner.name) or (emp and emp.name) or '',
                'login': user.login or '',
                'email': email_val,
                'phone': phone_val,
                'mobile': mobile_val,
                'image_128': img_str,
                'job_title': job_title,
                'department': department,
                'manager': manager,
                'expense_manager': expense_manager,
            }
        except Exception as e:
            import logging
            _logger = logging.getLogger(__name__)
            _logger.exception("CRM profile load error: %s", e)
            u = request.env.user.sudo()
            return {
                'id': u.id,
                'name': u.name or '',
                'login': u.login or '',
                'email': u.email or (u.partner_id and u.partner_id.email) or '',
                'phone': getattr(u, 'phone', None) or (u.partner_id and u.partner_id.phone) or '',
                'mobile': getattr(u, 'mobile', None) or (u.partner_id and u.partner_id.mobile) or '',
                'image_128': False,
                'job_title': (getattr(u, 'crm_job_id', None) and u.crm_job_id.name) or '',
                'department': (getattr(u, 'crm_department_id', None) and u.crm_department_id.name) or '',
                'manager': (getattr(u, 'crm_manager_id', None) and u.crm_manager_id.name) or '',
                'expense_manager': (request.env['service.ticket'].sudo()._get_voucher_approver_for_employee(u).name if request.env['service.ticket'].sudo()._get_voucher_approver_for_employee(u) else (getattr(u, 'crm_expense_manager_id', None) and u.crm_expense_manager_id.name)) or '',
            }

    @http.route('/crm/user/save_profile', type='jsonrpc', auth='user')
    def save_user_profile(self, name=None, login=None, email=None, phone=None, mobile=None, **kw):
        try:
            user = request.env.user.sudo()
            partner = user.partner_id.sudo() if user.partner_id else False
            user_vals = {}
            partner_vals = {}

            if login:
                cleaned_login = login.strip()
                if cleaned_login != user.login:
                    existing = request.env['res.users'].sudo().search([
                        ('login', '=ilike', cleaned_login),
                        ('id', '!=', user.id)
                    ], limit=1)
                    if existing:
                        return {'success': False, 'error': f"Login ID '{cleaned_login}' is already in use by another user."}
                    user_vals['login'] = cleaned_login

            if name:
                clean_name = name.strip()
                user_vals['name'] = clean_name
                if partner:
                    partner_vals['name'] = clean_name

            if email is not None:
                clean_email = email.strip()
                user_vals['email'] = clean_email
                if partner:
                    partner_vals['email'] = clean_email

            if phone is not None:
                clean_phone = phone.strip()
                if hasattr(user, 'phone'):
                    user_vals['phone'] = clean_phone
                if partner:
                    partner_vals['phone'] = clean_phone

            if mobile is not None:
                clean_mobile = mobile.strip()
                if hasattr(user, 'mobile'):
                    user_vals['mobile'] = clean_mobile
                if partner:
                    partner_vals['mobile'] = clean_mobile

            if user_vals:
                user.write(user_vals)
            if partner_vals and partner:
                partner.write(partner_vals)

            # Sync linked employee
            emp = request.env['hr.employee'].sudo().search([('user_id', '=', user.id)], limit=1)
            if emp:
                emp_vals = {}
                if name:
                    emp_vals['name'] = clean_name
                if email is not None:
                    emp_vals['work_email'] = clean_email
                if phone is not None:
                    emp_vals['work_phone'] = clean_phone
                if mobile is not None:
                    emp_vals['mobile_phone'] = clean_mobile
                if emp_vals:
                    emp.write(emp_vals)

            return {'success': True}
        except Exception as e:
            return {'success': False, 'error': str(e)}

class PersistentHome(Home):
    @http.route('/', type='http', auth="none")
    def index(self, s_action=None, **kw):
        if request.session.uid:
            return request.redirect('/app/action-435')
        return super(PersistentHome, self).index(s_action=s_action, **kw)

    @http.route('/web/login', type='http', auth="public", sitemap=False)
    def web_login(self, redirect=None, **kw):
        if request.session.uid and not redirect and not kw.get('message') and not request.params.get('message'):
            return request.redirect('/app/action-435')
        
        response = super(PersistentHome, self).web_login(redirect=redirect, **kw)
        
        if request and request.session and request.session.uid:
            try:
                request.future_response.set_cookie('session_id', request.session.sid, max_age=SESSION_1_YEAR, httponly=True)
            except Exception:
                pass
                
        return response

try:
    from odoo.addons.auth_signup.controllers.main import AuthSignupHome

    class CustomAuthSignupHome(AuthSignupHome):
        def _get_user_branding(self, target_user, template_key='employee_invitation'):
            """Return (comp_name, logo_data_uri) for frontend activation/status pages matching Default Company."""
            import base64
            comp = (target_user.company_id if target_user else False) or request.env.company
            comp_name = comp.name if comp else 'YantraConnect CRM'
            logo_src = ''
            tmpl = request.env['auth.email.template'].sudo().search([('template_key', '=', template_key)], limit=1)
            if tmpl:
                comp_name, logo_data = tmpl._resolve_branding(user=target_user)
                logo_bytes, sub = tmpl._prepare_logo_image_bytes(logo_data)
                if logo_bytes:
                    logo_src = f"data:image/{sub};base64,{base64.b64encode(logo_bytes).decode('ascii')}"
            elif comp and comp.with_context(bin_size=False).logo:
                raw = comp.with_context(bin_size=False).logo
                b64 = raw.decode('utf-8') if isinstance(raw, bytes) else str(raw)
                logo_src = f"data:image/png;base64,{b64}"
            return comp_name, logo_src

        def _render_status_page(self, target_user, title, message, alert_type='danger', template_key='employee_invitation'):
            comp_name, logo_src = self._get_user_branding(target_user, template_key=template_key)
            return request.render('crm_whitelabel.invitation_status_page', {
                'comp_name': comp_name,
                'logo_src': logo_src,
                'title': title,
                'message': message,
                'alert_type': alert_type,
            })

        def _check_session_access(self, target_user, target_url, is_reset=False):
            """Block non-admin logged-in users (e.g. Virat opening Dummy's link); allow Admin logout for testing."""
            uid = request.session.uid
            if not uid or uid == target_user.id:
                return None
            if uid in (1, 2) or request.env.user._is_admin():
                from urllib.parse import quote_plus
                return request.redirect(f"/web/session/logout?redirect={quote_plus(target_url)}")
            if is_reset:
                msg = f"Access Denied: This password reset link is strictly for User ID '{target_user.login}'. Another user cannot open or reset their password using this link."
            else:
                msg = f"Access Denied: This invitation link belongs to User ID '{target_user.login}'. You cannot activate or reject another user's invitation."
            return self._render_status_page(
                target_user, title='Access Restricted', message=msg, alert_type='danger',
                template_key='reset_password' if is_reset else 'employee_invitation',
            )

        @http.route('/web/reset_password', type='http', auth='public', website=True, sitemap=False)
        def web_auth_reset_password(self, *args, **kw):
            import secrets
            from urllib.parse import quote_plus
            token = (kw.get('token') or request.params.get('token') or '').strip()

            try:
                # CASE 1: Link opened or new password submitted with token
                if token:
                    target_user = request.env['res.users'].sudo().search([('active_reset_token', '=', token)], limit=1)
                    if not target_user:
                        return self._render_status_page(
                            None, title='Invalid or Expired Link',
                            message="This password reset link is invalid or has expired. Please request a new reset link.",
                            alert_type='danger', template_key='reset_password',
                        )

                    db = (kw.get('db') or request.params.get('db') or request.env.cr.dbname or '').strip()
                    target_url = f"/web/reset_password?db={db}&token={token}" if db else f"/web/reset_password?token={token}"
                    session_block = self._check_session_access(target_user, target_url, is_reset=True)
                    if session_block:
                        return session_block

                    # Check configured expiration
                    exp_at = getattr(target_user, 'reset_expires_at', False)
                    if exp_at and fields.Datetime.now() > exp_at:
                        target_user.sudo().write({'active_reset_token': False, 'reset_expires_at': False})
                        return self._render_status_page(
                            target_user, title='Link Expired',
                            message="This password reset link has expired. Please request a new reset link.",
                            alert_type='danger', template_key='reset_password',
                        )

                    # Block any attempt to switch or submit another User ID (e.g. Virat on Dummy's link)
                    submitted_login = (kw.get('login') or request.params.get('login') or '').strip()
                    allowed_values = {v for v in (target_user.login, target_user.email, target_user.partner_id.email) if v}
                    if submitted_login and submitted_login not in allowed_values:
                        return self._render_status_page(
                            target_user, title='Access Restricted',
                            message=f"Access Denied: This password reset link is strictly for User ID '{target_user.login}'. Another user cannot open or reset their password using this link.",
                            alert_type='danger', template_key='reset_password',
                        )

                    try:
                        qcontext = self.get_auth_signup_qcontext()
                    except Exception:
                        qcontext = {}
                    qcontext.update({
                        'token': token,
                        'login': target_user.email or target_user.partner_id.email or target_user.login,
                        'name': target_user.login,
                        'reset_password_enabled': True,
                        'error': False,
                        'message': False,
                        'invalid_token': False,
                    })

                    if request.httprequest.method == 'POST':
                        password = kw.get('password') or ''
                        confirm_password = kw.get('confirm_password') or ''
                        if not password or password != confirm_password:
                            qcontext['error'] = "Passwords do not match. Please enter the same password twice."
                            return request.render('auth_signup.signup', qcontext)
                        try:
                            target_user.sudo().write({
                                'password': password,
                                'reset_expires_at': False,
                                'active_reset_token': False,
                            })
                        except Exception as pwd_err:
                            qcontext['error'] = str(pwd_err)
                            return request.render('auth_signup.signup', qcontext)

                        msg = quote_plus("Password reset successfully! Please log in with your new password.")
                        return request.redirect(f"/web/session/logout?redirect=/web/login%3Flogin%3D{quote_plus(target_user.login)}%26message%3D{msg}")

                    return request.render('auth_signup.signup', qcontext)

                qcontext = self.get_auth_signup_qcontext()

                # CASE 2: Requesting Reset Email (Initial forgot password request, no token)
                if request.httprequest.method == 'POST':
                    login_val = (kw.get('login') or qcontext.get('login') or '').strip()
                    user = request.env['res.users'].sudo().search([('login', '=', login_val)], limit=1)
                    if not user:
                        email_matches = request.env['res.users'].sudo().search([('email', '=', login_val)])
                        if len(email_matches) > 1:
                            qcontext['error'] = "Multiple accounts share this email address. Please enter your specific User ID to reset your password."
                            return request.render('auth_signup.reset_password', qcontext)
                        user = email_matches[:1]

                    if not user:
                        qcontext['error'] = "No account found with this User ID. Please verify your User ID or contact your administrator."
                        return request.render('auth_signup.reset_password', qcontext)

                    inv_state = getattr(user, 'invitation_state', False)
                    if inv_state == 'pending':
                        qcontext['error'] = "Your account is pending activation. Please use the activation link sent in your invitation email first."
                        return request.render('auth_signup.reset_password', qcontext)
                    if inv_state == 'rejected':
                        qcontext['error'] = "Your account invitation was rejected. Please contact your administrator for a new invitation."
                        return request.render('auth_signup.reset_password', qcontext)
                    if inv_state == 'new':
                        request.env.cr.execute("SELECT COALESCE(password, '') FROM res_users WHERE id = %s", [user.id])
                        row = request.env.cr.fetchone()
                        if not row or not row[0]:
                            qcontext['error'] = "Your account is not activated yet. Please use the activation link sent in your invitation email first."
                            return request.render('auth_signup.reset_password', qcontext)

                    if getattr(user, 'is_left_employee', False):
                        qcontext['error'] = "This employee account is inactive. Please contact your system administrator."
                        return request.render('auth_signup.reset_password', qcontext)

                    user_email = user.email or (user.partner_id and user.partner_id.email)
                    if not user_email or not user_email.strip():
                        qcontext['error'] = "No email address is linked to this account. Please contact your administrator to add your email."
                        return request.render('auth_signup.reset_password', qcontext)

                    # Check if dynamic Template 2 is configured
                    tmpl = request.env['auth.email.template'].sudo().search([('template_key', '=', 'reset_password')], limit=1)
                    hours = 24
                    if tmpl and tmpl.link_expiry_value:
                        val = tmpl.link_expiry_value
                        unit = tmpl.link_expiry_unit or 'hours'
                        hours = val * 24 if unit == 'days' else val
                        request.env['ir.config_parameter'].sudo().set_param('auth_signup.reset_password.validity.hours', str(hours))

                    reset_tok = secrets.token_urlsafe(32)
                    reset_vals = {
                        'reset_expires_at': fields.Datetime.now() + timedelta(hours=hours),
                        'active_reset_token': reset_tok,
                    }
                    user.sudo().write({k: v for k, v in reset_vals.items() if k in user._fields})

                    raw_url = f"/web/reset_password?db={request.env.cr.dbname}&token={reset_tok}"
                    if tmpl:
                        reset_url = tmpl._normalize_action_url(raw_url)
                    else:
                        base_url = request.httprequest.host_url.rstrip('/')
                        reset_url = f"{base_url}{raw_url}"
                        if '34.14.132.247' in reset_url and ':8070' not in reset_url:
                            reset_url = reset_url.replace('34.14.132.247', '34.14.132.247:8070')

                    mail_server = request.env['ir.mail_server'].sudo().search([('active', '=', True)], limit=1)
                    try:
                        if tmpl:
                            tmpl.send_templated_email(
                                user=user,
                                recipient_email=user_email,
                                action_url=reset_url,
                                mail_server=mail_server,
                                raise_exception=True,
                            )
                        else:
                            company = user.company_id or request.env.company
                            comp_name = company.name if company else "CRM"
                            user_smtp = mail_server.smtp_user if mail_server and mail_server.smtp_user else 'crm@yantradynamics.in'
                            mail_values = {
                                'subject': f"Password Reset Instructions - {comp_name}",
                                'body_html': f"""
                                <div style="font-family: Arial, sans-serif; max-width: 520px; margin: 0 auto; padding: 30px; border: 1px solid #E2E8F0; border-radius: 12px; background: #FFFFFF;">
                                    <h2 style="color: #1a3d6e; margin: 0 0 15px 0;">{comp_name}</h2>
                                    <p style="color: #1E293B; font-size: 14px;">Hello <strong>{user.name}</strong>,</p>
                                    <p style="color: #475569; font-size: 14px;">A password reset was requested for your CRM account. Click the button below:</p>
                                    <div style="text-align: center; margin: 30px 0;">
                                        <a href="{reset_url}" style="background: #1a3d6e; color: #FFFFFF; text-decoration: none; padding: 12px 30px; border-radius: 6px; font-weight: bold; font-size: 14px; display: inline-block;">Reset Password</a>
                                    </div>
                                    <p style="color: #64748B; font-size: 12px;">If you did not request a password reset, you can safely ignore this email.</p>
                                </div>
                                """,
                                'email_to': user_email,
                                'email_from': f"{comp_name} <{user_smtp}>",
                                'auto_delete': True,
                            }
                            if mail_server:
                                mail_values['mail_server_id'] = mail_server.id
                            mail = request.env['mail.mail'].sudo().create(mail_values)
                            mail.send(raise_exception=True)
                        qcontext['message'] = f"A password reset link has been sent to {user_email}. Please check your inbox or spam folder."
                        return request.render('auth_signup.reset_password', qcontext)
                    except Exception as mail_err:
                        import logging
                        _logger = logging.getLogger(__name__)
                        _logger.exception("Mail delivery error: %s", mail_err)
                        qcontext['error'] = f"Failed to send email: {str(mail_err)}"
                        return request.render('auth_signup.reset_password', qcontext)

                return super(CustomAuthSignupHome, self).web_auth_reset_password(*args, **kw)
            except Exception as e:
                import logging
                _logger = logging.getLogger(__name__)
                _logger.exception("Error in web_auth_reset_password: %s", e)
                try:
                    qcontext = self.get_auth_signup_qcontext()
                except Exception:
                    qcontext = {}
                qcontext['error'] = str(e)
                return request.render('auth_signup.reset_password', qcontext)

        def _resolve_invitation_user(self, token):
            """Find invited user strictly by active_invitation_token; return (user, error_message, redirect_login)."""
            if not token:
                return False, "This invitation link is invalid, has expired, or was rejected. Please contact your administrator for a new invitation.", False
            target_user = request.env['res.users'].sudo().search([('active_invitation_token', '=', token)], limit=1)
            if not target_user:
                return False, "This invitation link is invalid, has expired, or was rejected. Please contact your administrator for a new invitation.", False
            if getattr(target_user, 'invitation_state', False) == 'confirmed':
                return target_user, None, target_user.login
            if getattr(target_user, 'invitation_state', False) == 'rejected':
                return target_user, "This invitation link is invalid, has expired, or was rejected. Please contact your administrator for a new invitation.", False
            exp_at = getattr(target_user, 'invitation_expires_at', False)
            if exp_at and fields.Datetime.now() > exp_at:
                target_user.sudo().write({'active_invitation_token': False, 'invitation_expires_at': False})
                return target_user, "This activation link has expired. Please contact your administrator to send a new invitation.", False
            return target_user, None, False

        @http.route('/web/signup', type='http', auth='public', website=True, sitemap=False)
        def web_auth_signup(self, *args, **kw):
            from urllib.parse import quote_plus
            token = (kw.get('token') or request.params.get('token') or '').strip()
            if not token:
                return request.redirect('/web/login')

            target_user, err_msg, already_login = self._resolve_invitation_user(token)
            if target_user:
                db = (kw.get('db') or request.params.get('db') or request.env.cr.dbname or '').strip()
                target_url = f"/web/signup?db={db}&token={token}" if db else f"/web/signup?token={token}"
                session_block = self._check_session_access(target_user, target_url, is_reset=False)
                if session_block:
                    return session_block

                # Block any attempt to tamper with or switch User ID (e.g. Virat on Dummy's invitation link)
                submitted_login = (kw.get('login') or request.params.get('login') or '').strip()
                if submitted_login and submitted_login != target_user.login:
                    return self._render_status_page(
                        target_user, title='Access Restricted',
                        message=f"Access Denied: This invitation link belongs to User ID '{target_user.login}'. You cannot activate or reject another user's invitation.",
                        alert_type='danger', template_key='employee_invitation',
                    )

            if already_login:
                msg = quote_plus("Your account is already activated. Please log in with your User ID and password.")
                return request.redirect(f"/web/login?login={quote_plus(already_login)}&message={msg}")

            comp_name, logo_src = self._get_user_branding(target_user, template_key='employee_invitation')
            if err_msg or not target_user:
                return request.render('crm_whitelabel.employee_activation_form', {
                    'comp_name': comp_name,
                    'logo_src': logo_src,
                    'show_form': False,
                    'error': err_msg or "This invitation link is invalid, has expired, or was rejected. Please contact your administrator for a new invitation.",
                })

            ctx = {
                'comp_name': comp_name,
                'logo_src': logo_src,
                'show_form': True,
                'token': token,
                'db': kw.get('db') or request.params.get('db') or request.env.cr.dbname,
                'user_login': target_user.login,
                'error': False,
            }

            if request.httprequest.method == 'POST':
                password = kw.get('password') or ''
                confirm_password = kw.get('confirm_password') or ''
                if not password or password != confirm_password:
                    ctx['error'] = "Passwords do not match. Please enter the same password twice."
                    return request.render('crm_whitelabel.employee_activation_form', ctx)
                try:
                    # Set password, mark Confirmed, invalidate token (Template 3 fires automatically; no auto employee created)
                    target_user.sudo().write({
                        'password': password,
                        'invitation_state': 'confirmed',
                        'invitation_expires_at': False,
                        'active_invitation_token': False,
                    })
                except Exception as pwd_err:
                    ctx['error'] = str(pwd_err)
                    return request.render('crm_whitelabel.employee_activation_form', ctx)

                msg = quote_plus("Account activated successfully! Please log in with your User ID and password.")
                return request.redirect(f"/web/session/logout?redirect=/web/login%3Flogin%3D{quote_plus(target_user.login)}%26message%3D{msg}")

            return request.render('crm_whitelabel.employee_activation_form', ctx)

        @http.route('/web/invitation/reject', type='http', auth='public', website=True, sitemap=False)
        def web_invitation_reject(self, *args, **kw):
            token = (kw.get('token') or request.params.get('token') or '').strip()
            target_user, err_msg, already_login = self._resolve_invitation_user(token)

            if target_user:
                db = (kw.get('db') or request.params.get('db') or request.env.cr.dbname or '').strip()
                target_url = f"/web/invitation/reject?db={db}&token={token}" if db else f"/web/invitation/reject?token={token}"
                session_block = self._check_session_access(target_user, target_url, is_reset=False)
                if session_block:
                    return session_block

                req_login = (kw.get('login') or request.params.get('login') or '').strip()
                if req_login and req_login != target_user.login:
                    return self._render_status_page(
                        target_user, title='Access Restricted',
                        message=f"Access Denied: This invitation link belongs to User ID '{target_user.login}'. You cannot activate or reject another user's invitation.",
                        alert_type='danger', template_key='employee_invitation',
                    )

            if already_login:
                return self._render_status_page(
                    target_user, title='Already Activated',
                    message="Your account is already activated. Please log in with your User ID and password.",
                    alert_type='info', template_key='employee_invitation',
                )

            if err_msg or not target_user:
                return self._render_status_page(
                    target_user, title='Invalid or Expired Link',
                    message=err_msg or "This invitation link is invalid, has expired, or was rejected. Please contact your administrator for a new invitation.",
                    alert_type='danger', template_key='employee_invitation',
                )

            target_user.sudo().write({
                'invitation_state': 'rejected',
                'invitation_expires_at': False,
                'rejected_invitation_token': token,
                'active_invitation_token': False,
            })
            return self._render_status_page(
                target_user, title='Invitation Rejected',
                message=f"Invitation Rejected: The invitation for User ID '{target_user.login}' has been declined and this link is no longer valid.",
                alert_type='warning', template_key='employee_invitation',
            )
except Exception:
    pass
