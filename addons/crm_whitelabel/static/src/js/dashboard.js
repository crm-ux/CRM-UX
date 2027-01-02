/** @odoo-module **/
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, onMounted, onWillUnmount, useState } from "@odoo/owl";
import { rpc } from "@web/core/network/rpc";
import { user } from "@web/core/user";

class CrmDashboard extends Component {
    static template = "crm_whitelabel.Dashboard";
    setup() {
        this.actionService = useService("action");
        this.ormService = useService("orm");
        this.notification = useService("notification");
        this.dialogService = useService("dialog");

        this.state = useState({
            leads: 0, qualified: 0, opportunity: 0, won: 0,
            stageLead: 0, stageContacted: 0, stageTechDisc: 0, stageQualified: 0, stageSent: 0,
            stageOpportunity: 0, stageQuotes: 0, stageNegotiation: 0, stageOrderExp: 0, stageWon: 0,
            leadsTotal: 0,
            quotesDraft: 0, quotesSent: 0, quotesNeg: 0, quotesOrderExp: 0, exhibitionContacts: 0,
            priorityLow: 0, priorityMedium: 0, priorityHigh: 0,
            priorityLowVal: 0, priorityMediumVal: 0, priorityHighVal: 0,
            meetingsThisMonth: 0, upcomingEvents: 0,
            customers: 0, quotes: 0, products: 0, users: 0,
            equipmentTotal: 0, equipmentActive: 0, equipmentInactive: 0, equipmentRepair: 0, equipmentStopped: 0,
            quoteRevenue: 0, wonRevenue: 0, todayRevenue: 0,
            ticketTotal: 0, ticketOpen: 0, ticketOngoing: 0, ticketClosed: 0,
            invoiceCreated: 0, invoicePending: 0,
            stageLeadVal: 0, stageContactedVal: 0, stageTechDiscVal: 0, stageQualifiedVal: 0, stageOpportunityVal: 0,
            stageQuotesVal: 0, stageSentVal: 0, stageNegotiationVal: 0, stageOrderExpVal: 0, stageWonVal: 0,
            pipelineTotalVal: 0,
            invoiceCreatedVal: 0, invoicePendingVal: 0,
            amcTotalVal: 0, amcDraftVal: 0, amcActiveVal: 0, amcExpiredVal: 0,
            amcInvoiceCreated: 0, amcInvoicePending: 0,
            amcInvoiceCreatedVal: 0, amcInvoicePendingVal: 0,
            amcViewMode: 'contract', // 'contract' or 'invoice'
            equipmentTotalVal: 0, equipmentActiveVal: 0, equipmentInactiveVal: 0, equipmentRepairVal: 0,
            ticketTotalVal: 0, ticketOpenVal: 0, ticketOngoingVal: 0, ticketClosedVal: 0,
            stockTotalVal: 0,
            seriesSubmenuOpen: false,
            orgSubmenuOpen: false,
            userName: user.name || "User",
            companyName: "", companyLogo: "", heroImage: "",
            greeting: "", todayDate: "",
            companies: [], selectedCompanies: [],
            companyDropdownOpen: false, userDropdownOpen: false,
            sidebarOpen: false,
            productStockCount: 0,
            isAdmin: Boolean(user.isAdmin),
            canAssignTask: false,
            // Permission flags for Quick Access
            canAccessQuickMenu: false,
            canViewCustomer: false,
            canViewProduct: false,
            canViewProductStock: false,
            canCreateProductStock: false,
            canEditProductStock: false,
            canDeleteProductStock: false,
            canViewExhibition: false,
            canViewEquipment: false,
            canViewUsers: false,
            canCreateCompany: false,
            canExport: false,
            canLog: false,
            loading: true,
            isReady: false,
            viewAsUserId: null,
            viewAsUserName: "",
            viewAsModalOpen: false,
            internalUsers: [],
            selectedViewAsId: null,
            viewAsDropdownOpen: false,
            adminMenuOpen: false, notifOpen: false,
            notifCount: 0, notifications: [],
            searchQuery: "", searchResults: [], searchOpen: false, mobileSearchOpen: false,
            globalSearchQuery: "",
            globalSearchOpen: false,
            globalSearchLoading: false,
            globalSearchResults: [],
            createPerms: {},
            taskDialogOpen: false, selectedUser: null,
            taskNote: "", taskTitle: "",
            taskMemberSearch: "",
            assignableUsers: [],
            taskAttachmentName: "",
            taskAttachmentData: null,
            taskDeadline: "",
            taskLoadingUsers: false,
            taskSubmitting: false,
            taskDetailModalOpen: false,
            selectedTaskDetail: null,
            accessModalOpen: false, accessModalModule: "",
            // My Profile Modal State
            profileModalOpen: false,
            profileActiveTab: "contact",
            profileLoading: false,
            profileSaving: false,
            profileData: {
                id: null,
                name: user.name || "",
                login: user.login || "",
                email: "",
                phone: "",
                mobile: "",
                image_128: null,
                tz: "Asia/Calcutta",
                lang: "en_US",
                notification_type: "email",
                job_title: "",
                department: "",
                manager: "",
                expense_manager: "",
                timezones: [],
                langs: [],
            },
            // Change Password Modal State
            passwordModalOpen: false,
            oldPassword: "",
            newPassword: "",
            confirmPassword: "",
            passwordError: "",
            passwordLoading: false,
            showOldPassword: false,
            showNewPassword: false,
            showConfirmPassword: false,
            // Analytics State
            salesRangeMonths: 6,
            salesRangeOffset: 0,
            salesFiscalYear: null,
            fyDropdownOpen: false,
            scrubTooltip: { visible: false, left: 0, top: 0, date: "", val: "" },
            customDateModalOpen: false,
            customStartDateInput: "",
            customEndDateInput: "",
            customDateError: "",
            customRangeType: "month",
            customChartData: null,
            complaintBreakdown: 0,
            complaintPm: 0,
            complaintFreeCall: 0,
            complaintInstallation: 0,
            amcExpired: 0,
            amcExpiredVal: 0,
            amcExpiring30: 0,
            amcExpiring30Val: 0,
            amcExpiring30Pct: 0,
            amcExpiring60: 0,
            amcExpiring60Val: 0,
            amcExpiring60Pct: 0,
            amcSecure: 0,
            amcSecureVal: 0,
            amcSecurePct: 0,
            lowStockItems: [],
            outOfStockCount: 0,
            lowStockCount: 0,
            totalRegisteredStock: 0,
            customSalesTrend: null,
            realSalesMonths: [],
            // Customer Classification & Quote Discount Analytics Cards
            custClassMatrix: [],
            totalPipelineLeads: 0,
            classifiedLeadsCount: 0,
            unclassifiedCount: 0,
            custClassTotalWon: 0,
            quoteDiscount: null,
        });

        // Check admin status reliably using user service
        const isAdm = Boolean(user.isAdmin);
        this.state.isAdmin = isAdm;
        this.state.canManageExpenseSettings = isAdm;

        // Restore View As user from sessionStorage only (resets when website/tab is closed)
        try {
            localStorage.removeItem("crm_view_as_uid");
            localStorage.removeItem("crm_view_as_uname");
            const savedUid = sessionStorage.getItem("crm_view_as_uid");
            const savedName = sessionStorage.getItem("crm_view_as_uname");
            if (savedUid && isAdm) {
                this.state.viewAsUserId = parseInt(savedUid, 10);
                this.state.viewAsUserName = savedName || "";
                this.state.selectedViewAsId = parseInt(savedUid, 10);
                this.state.isAdmin = false;
            }
        } catch (e) { }

        // Expose helper on window for testing: window.testAssignWork()
        window.testAssignWork = () => this.openAssignTaskWizard();

        onMounted(() => {
            this.checkAdminStatus().then(() => {
                this.loadCompanies().then(() => {
                    this.loadStats();
                    this.loadSalesTrendRange(this.state.salesRangeMonths || 6);
                });
            });
            this.loadNotifCount();
            this.loadCompanyInfo();
            this.setGreeting();
            this.setDate();

            this.notifPollTimer = setInterval(() => {
                this.loadNotifCount();
            }, 3000);

            if (this.env && this.env.services && this.env.services.bus_service) {
                try {
                    const bs = this.env.services.bus_service;
                    const handleNotificationEvent = (notifications) => {
                        for (const notif of (notifications || [])) {
                            const type = notif.type;
                            const p = notif.payload || {};
                            if (type === "simple_notification" || type === "crm_notification") {
                                // Odoo core notification_service handles the popup toast natively.
                                // We refresh the unread notification badge counter here.
                            }
                        }
                        this.loadNotifCount();
                    };
                    if (typeof bs.addEventListener === "function") {
                        bs.addEventListener("notification", ({ detail: notifications }) => {
                            handleNotificationEvent(notifications);
                        });
                    }
                    if (typeof bs.subscribe === "function") {
                        bs.subscribe(() => {
                            this.loadNotifCount();
                        });
                    }
                } catch (busErr) {
                    console.warn("Bus service subscribe warning:", busErr);
                }
            }

            this._onPageScroll = (ev) => {
                if (!this.state.globalSearchOpen) return;
                if (ev.target && ev.target.closest && ev.target.closest(".crm-global-search-dropdown")) {
                    return; // ignore scrolls inside the results dropdown
                }
                this.state.globalSearchOpen = false;
            };
            document.addEventListener("scroll", this._onPageScroll, true);

            document.addEventListener('click', (e) => {
                if (!e.target.closest('.crm-dropdown-container')) {
                    this.state.userDropdownOpen = false;
                    this.state.companyDropdownOpen = false;
                    this.state.notifOpen = false;
                }
                if (!e.target.closest('.crm-admin-multiselect')) this.state.adminMenuOpen = false;
                if (!e.target.closest('.crm-search-box')) this.state.searchOpen = false;
                if (!e.target.closest('.crm-fy-container')) this.state.fyDropdownOpen = false;
            });

            this._handleKeyDown = (e) => {
                if (e.code === "Space" || e.key === " ") {
                    this._isSpaceKeyDown = true;
                }
            };
            this._handleKeyUp = (e) => {
                if (e.code === "Space" || e.key === " ") {
                    this._isSpaceKeyDown = false;
                }
            };
            window.addEventListener('keydown', this._handleKeyDown, true);
            window.addEventListener('keyup', this._handleKeyUp, true);
        });

        onWillUnmount(() => {
            if (this._onPageScroll) {
                document.removeEventListener("scroll", this._onPageScroll, true);
            }
        });

        onWillUnmount(() => {
            if (this.notifPollTimer) {
                clearInterval(this.notifPollTimer);
            }
            if (this._handleKeyDown) {
                window.removeEventListener('keydown', this._handleKeyDown, true);
            }
            if (this._handleKeyUp) {
                window.removeEventListener('keyup', this._handleKeyUp, true);
            }
        });
    }
    setGreeting() {
        const h = new Date().getHours();
        this.state.greeting = h < 12 ? "Good Morning" : h < 17 ? "Good Afternoon" : "Good Evening";
    }
    setDate() {
        this.state.todayDate = new Date().toLocaleDateString('en-IN', { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' });
    }
    openSettings() {
        this.go("custom_crm_extended.action_expense_setting");
    }
    openTermsConditions() {
        this.go("custom_crm_extended.action_sale_terms_template");
    }
    openMyVouchers(ev) {
        const uid = this.state.viewAsUserId || user.userId;
        this.go({
            type: "ir.actions.act_window",
            name: "My Vouchers",
            res_model: "service.ticket.voucher.batch",
            views: [[false, "list"], [false, "form"]],
            domain: [["user_id", "=", uid]],
            context: {
                default_user_id: uid,
                search_default_filter_my_vouchers: 1,
            },
            target: "current",
        });
    }
    async openVoucherManagement(ev) {
        const uid = this.state.viewAsUserId || user.userId;
        let actionDomain = false;
        if (this.state.viewAsUserId) {
            try {
                actionDomain = await rpc("/web/dataset/call_kw", {
                    model: "res.users",
                    method: "get_user_voucher_batch_domain",
                    args: [],
                    kwargs: { user_id: uid },
                });
            } catch (e) { }
        }
        this.go({
            type: "ir.actions.act_window",
            name: "Voucher Submissions",
            res_model: "service.ticket.voucher.batch",
            views: [[false, "list"], [false, "form"]],
            domain: actionDomain || [],
            context: {
                view_as_user_id: uid,
            },
            target: "current",
        });
    }

    openEquipmentSeries() {
        this.go({
            type: "ir.actions.act_window",
            name: "Equipment Series",
            res_model: "ir.sequence",
            views: [[false, "list"], [false, "form"]],
            domain: [["code", "in", ["crm.equipment.id", "crm.equipment.serial"]]],
            context: {
                active_test: false,
                default_code: "crm.equipment.id",
            },
        });
    }

    openServiceTicketSeries() {
        this.go({
            type: "ir.actions.act_window",
            name: "Service Ticket Series",
            res_model: "ir.sequence",
            views: [[false, "list"], [false, "form"]],
            domain: [["code", "=", "service.ticket"]],
            context: {
                active_test: false,
                default_code: "service.ticket",
            },
        });
    }

    openQuotationSeries() {
        this.go({
            type: "ir.actions.act_window",
            name: "Quotation Series",
            res_model: "ir.sequence",
            views: [[false, "list"], [false, "form"]],
            domain: [["code", "in", ["sale.order", "crm.quote"]]],
            context: {
                active_test: false,
                default_code: "sale.order",
            },
        });
    }

    openProductStock() {
        if (!this.state.isAdmin && !this.state.canViewProductStock) {
            this.showAccessDenied("Products Stock");
            return;
        }
        this.go({
            type: "ir.actions.act_window",
            name: "Product Stock Registry",
            res_model: "crm.product.stock",
            views: [[false, "list"]],
            context: {
                create: Boolean(this.state.isAdmin || this.state.canCreateProductStock),
                edit: Boolean(this.state.isAdmin || this.state.canEditProductStock),
                delete: Boolean(this.state.isAdmin || this.state.canDeleteProductStock),
            },
        });
    }

    openTaskManagement() {
        // Can create if Admin or Manager (has canAssignTask privilege)
        const canCreate = Boolean(this.state.isAdmin || this.state.canAssignTask);
        this.go({
            type: "ir.actions.act_window",
            name: "Task Management",
            res_model: "crm.task.management",
            views: [[false, "list"], [false, "form"]],
            target: "current",
            context: {
                create: canCreate,
            },
        });
    }

    async checkAdminStatus() {
        const uid = this.state.viewAsUserId || user.userId;
        if (this.state.viewAsUserId) {
            this.state.isAdmin = false;
        } else {
            this.state.isAdmin = Boolean(user.isAdmin);
        }

        try {
            const canAssign = await rpc("/web/dataset/call_kw", {
                model: "res.users",
                method: "check_can_assign_task",
                args: [],
                kwargs: { user_id: uid },
            });
            this.state.canAssignTask = Boolean(canAssign);
        } catch (e) {
            this.state.canAssignTask = Boolean(this.state.isAdmin);
        }

        try {
            const canManageExpense = await rpc("/web/dataset/call_kw", {
                model: "res.users",
                method: "check_can_manage_vouchers",
                args: [],
                kwargs: { user_id: uid },
            });
            this.state.canManageExpenseSettings = Boolean(canManageExpense);
        } catch (e) {
            try {
                const fallback = await rpc("/web/dataset/call_kw", {
                    model: "expense.setting",
                    method: "user_has_expense_settings_access",
                    args: [],
                    kwargs: { user_id: uid },
                });
                this.state.canManageExpenseSettings = Boolean(fallback);
            } catch (err) {
                this.state.canManageExpenseSettings = Boolean(this.state.isAdmin);
            }
        }
    }

    async loadCompanyInfo() {
        try {
            const isAdmin = Boolean(user.isAdmin || user.userId === 1 || user.userId === 2);
            let domain = [];
            if (!isAdmin) {
                const uData = await rpc("/web/dataset/call_kw", { model: "res.users", method: "read", args: [[user.userId], ["company_ids"]], kwargs: {} });
                const allowedIds = (uData && uData[0] && uData[0].company_ids) ? uData[0].company_ids : [];
                domain = allowedIds.length ? [["id", "in", allowedIds]] : [];
            }
            const res = await rpc("/web/dataset/call_kw", { model: "res.company", method: "search_read", args: [domain], kwargs: { fields: ["id", "name", "logo_web"], limit: 20 } });
            if (res && res.length > 0) {
                // Store all companies for dynamic name
                this.state._allCompanies = res;
                this._updateCompanyDisplay();
                // Logo from first company
                if (res[0].logo_web) this.state.companyLogo = "data:image/png;base64," + res[0].logo_web;
            }
        } catch (e) { }
    }

    _updateCompanyDisplay() {
        const all = this.state._allCompanies || [];
        const selected = this.state.selectedCompanies || [];
        if (!all.length) return;
        if (selected.length === 0 || selected.length === all.length) {
            // All selected - show first company name
            this.state.companyName = all[0].name || "";
        } else if (selected.length === 1) {
            // One selected - show that company name
            const found = all.find(c => c.id === selected[0]);
            this.state.companyName = found ? found.name : all[0].name;
        } else {
            // Multiple selected - show first selected company name
            const found = all.find(c => c.id === selected[0]);
            this.state.companyName = found ? found.name : all[0].name;
        }
    }

    toggleSidebar() { this.state.sidebarOpen = !this.state.sidebarOpen; }
    toggleAdminMenu() { this.state.adminMenuOpen = !this.state.adminMenuOpen; }
    toggleUserDropdown() { this.state.userDropdownOpen = !this.state.userDropdownOpen; this.state.companyDropdownOpen = false; }
    toggleCompanyDropdown() { this.state.companyDropdownOpen = !this.state.companyDropdownOpen; this.state.userDropdownOpen = false; }
    async loadCompanies() {
        try {
            const isAdmin = Boolean(user.isAdmin || user.userId === 1 || user.userId === 2);
            let domain = [];
            if (!isAdmin) {
                const uData = await rpc("/web/dataset/call_kw", { model: "res.users", method: "read", args: [[user.userId], ["company_ids"]], kwargs: {} });
                const allowedIds = (uData && uData[0] && uData[0].company_ids) ? uData[0].company_ids : [];
                domain = allowedIds.length ? [["id", "in", allowedIds]] : [];
            }
            const res = await rpc("/web/dataset/call_kw", { model: "res.company", method: "search_read", args: [domain], kwargs: { fields: ["id", "name"], limit: 20 } });
            this.state.companies = res || [];
            const activeIds = (user.activeCompanies || []).map(c => c.id);
            this.state.selectedCompanies = activeIds.length ? activeIds : (res || []).map(c => c.id);
            this._updateCompanyDisplay();
        } catch (e) { this.state.companies = []; }
    }
    toggleCompany(cid) {
        const idx = this.state.selectedCompanies.indexOf(cid);
        if (idx === -1) this.state.selectedCompanies.push(cid);
        else if (this.state.selectedCompanies.length > 1) this.state.selectedCompanies.splice(idx, 1);
        this._updateCompanyDisplay();
        try {
            user.activateCompanies(this.state.selectedCompanies, {
                includeChildCompanies: false,
                reload: false,
            });
        } catch (e) {
            console.error("activateCompanies failed:", e);
        }
        this.loadStats();
    }
    isCompanySelected(cid) { return this.state.selectedCompanies.includes(cid); }
    get selectedCompanyLabel() {
        const names = this.state.companies.filter(c => this.state.selectedCompanies.includes(c.id)).map(c => c.name);
        if (names.length === 0) return "Select Company";
        if (names.length === 1) return names[0];
        return names.length + " Companies";
    }
    async _count(model, domain = []) {
        try {
            return await rpc("/web/dataset/call_kw", { model, method: "search_count", args: [domain], kwargs: {} });
        } catch (e) { return 0; }
    }
    async _sum(model, field, domain = []) {
        try {
            const res = await rpc("/web/dataset/call_kw", { model, method: "read_group", args: [domain, [field], []], kwargs: {} });
            return res[0] ? (res[0][field] || 0) : 0;
        } catch (e) { return 0; }
    }
    async _groupCount(model, groupField, domain = []) {
        try {
            const res = await rpc("/web/dataset/call_kw", { model, method: "read_group", args: [domain, ["id"], [groupField]], kwargs: { lazy: false } });
            const result = {};
            res.forEach(r => { result[r[groupField]] = r.id_count || 0; });
            return result;
        } catch (e) { return {}; }
    }
    async loadStats() {
        this.state.loading = true;
        try {
            const activeUserId = this.state.viewAsUserId || user.userId;
            const activeIsAdmin = this.state.viewAsUserId ? false : (this.state.isAdmin || user.isAdmin);
            this.state.isAdmin = activeIsAdmin;

            // Single RPC call for all stats & user permissions
            const s = await rpc("/web/dataset/call_kw", {
                model: "crm.lead", method: "get_dashboard_stats",
                args: [activeUserId, activeIsAdmin, this.state.selectedCompanies], kwargs: {}
            });
            // Permissions unpacked
            const perms = s.permissions || {};
            const isAdm = activeIsAdmin;
            const canViewLeadQuote = Boolean(perms.lead_quote_read || isAdm);
            const canViewCustomer = Boolean(perms.customer_read || isAdm);
            const canViewProduct = Boolean(perms.product_read || isAdm);
            const canViewProductStock = Boolean(perms.product_stock_read || isAdm);
            const canCreateProductStock = Boolean(perms.product_stock_create || isAdm);
            const canEditProductStock = Boolean(perms.product_stock_write || isAdm);
            const canDeleteProductStock = Boolean(perms.product_stock_unlink || isAdm);
            const canViewExhibition = Boolean(perms.exhibition_read || isAdm);
            const canViewEquipment = Boolean(perms.equipment_read || isAdm);
            const canViewTicket = Boolean(perms.ticket_read || isAdm);
            const canViewAmc = Boolean(perms.amc_read || isAdm);
            const canViewUsers = Boolean(perms.is_manager || isAdm);
            const canCreateCompany = Boolean(perms.can_create_company || isAdm);
            const canExport = Boolean(perms.can_export || isAdm);
            const canAccessQuickMenu = Boolean(isAdm || canViewCustomer || canViewProduct || canViewExhibition || canViewEquipment || canViewTicket || canViewAmc || canViewUsers || canCreateCompany);

            const lc = canViewLeadQuote ? (s.lead_counts || {}) : {}, qc = canViewLeadQuote ? (s.quote_counts || {}) : {};
            const stageLead = lc[0] || 0, stageContacted = lc[5] || 0, stageTechDisc = lc[7] || 0;
            const stageQualified = lc[10] || 0, stageOpportunity = lc[20] || 0;
            const quotesDraft = qc['draft'] || 0, quotesSent = qc['sent'] || 0;
            const quotesNeg = qc['negotiation'] || 0, quotesOrderExp = qc['order_expected'] || 0;
            const stageQuotes = lc[30] || 0;
            const stageSent = lc[35] || 0;
            const stageNegotiation = lc[40] || 0;
            const stageOrderExp = lc[50] || 0;
            const stageWon = lc[90] || 0;
            const won = stageWon;
            const quoteRevenue = canViewLeadQuote ? (s.quote_revenue || 0) : 0;
            const wonRevenue = canViewLeadQuote ? (s.won_revenue || 0) : 0;
            const monthlyRevenue = canViewLeadQuote ? (s.monthly_revenue !== undefined ? s.monthly_revenue : (s.won_revenue || 0)) : 0;
            const todayRevenue = canViewLeadQuote ? (s.today_revenue || 0) : 0;
            const quotes = quotesDraft + quotesSent + quotesNeg + quotesOrderExp;
            const leadsTotal = stageLead + stageContacted + stageTechDisc + stageQualified + stageOpportunity + stageQuotes + stageSent + stageNegotiation + stageOrderExp + stageWon;

            const lv = canViewLeadQuote ? (s.lead_values || {}) : {}, qv = canViewLeadQuote ? (s.quote_values || {}) : {};
            const stageLeadVal = lv[0] || 0, stageContactedVal = lv[5] || 0, stageTechDiscVal = lv[7] || 0;
            const stageQualifiedVal = lv[10] || 0, stageOpportunityVal = lv[20] || 0;
            const stageQuotesVal = qv['draft'] || lv[30] || 0;
            const stageSentVal = qv['sent'] || lv[35] || 0;
            const stageNegotiationVal = qv['negotiation'] || lv[40] || 0;
            const stageOrderExpVal = qv['order_expected'] || lv[50] || 0;
            const stageWonVal = qv['won'] || lv[90] || wonRevenue || 0;
            const pipelineTotalVal = stageLeadVal + stageContactedVal + stageTechDiscVal + stageQualifiedVal + stageOpportunityVal + stageQuotesVal + stageSentVal + stageNegotiationVal + stageOrderExpVal + stageWonVal;

            const invoiceCreated = canViewLeadQuote ? (s.invoice_created || 0) : 0;
            const invoiceCreatedVal = canViewLeadQuote ? (s.invoice_created_val || 0) : 0;
            const invoicePending = canViewLeadQuote ? (s.invoice_pending || 0) : 0;
            const invoicePendingVal = canViewLeadQuote ? (s.invoice_pending_val || 0) : 0;
            const customers = canViewCustomer ? (s.customers || 0) : 0;
            const products = canViewProduct ? (s.products || 0) : 0;
            const users = canViewUsers ? (s.users || 0) : 0;
            const exhibitionContacts = s.exhibition || 0;
            const pc = canViewLeadQuote ? (s.priority_counts || {}) : {};
            const pv = canViewLeadQuote ? (s.priority_values || {}) : {};
            const priorityLow = pc['low'] || 0, priorityMedium = pc['medium'] || 0, priorityHigh = pc['high'] || 0;
            const priorityLowVal = pv['low'] || 0, priorityMediumVal = pv['medium'] || 0, priorityHighVal = pv['high'] || 0;
            const meetingsThisMonth = s.meetings_this_month || 0, upcomingEvents = s.upcoming_events || 0;
            const leads = stageLead, qualified = stageQualified, opp = stageOpportunity;

            const eqCounts = canViewEquipment ? (s.equipment_counts || {}) : {};
            const eqVals = canViewEquipment ? (s.equipment_values || {}) : {};
            const equipmentTotal = eqCounts.total || 0;
            const equipmentActive = eqCounts.active || 0;
            const equipmentInactive = eqCounts.inactive || 0;
            const equipmentRepair = eqCounts.repair || 0;
            const equipmentTotalVal = eqVals.total || 0;
            const equipmentActiveVal = eqVals.active || 0;
            const equipmentInactiveVal = eqVals.inactive || 0;
            const equipmentRepairVal = eqVals.repair || 0;

            const tckCounts = canViewTicket ? (s.ticket_counts || {}) : {};
            const tckVals = canViewTicket ? (s.ticket_values || {}) : {};
            const ticketTotal = tckCounts.total || 0;
            const ticketOpen = tckCounts.open || 0;
            const ticketOngoing = tckCounts.ongoing || 0;
            const ticketClosed = tckCounts.closed || 0;
            const ticketTotalVal = tckVals.total || 0;
            const ticketOpenVal = tckVals.open || 0;
            const ticketOngoingVal = tckVals.ongoing || 0;
            const ticketClosedVal = tckVals.closed || 0;

            const amcCounts = canViewAmc ? (s.amc_counts || {}) : {};
            const amcVals = canViewAmc ? (s.amc_values || {}) : {};
            const amcTotal = amcCounts.total || 0;
            const amcDraft = amcCounts.draft || 0;
            const amcActive = amcCounts.active || 0;
            const amcExpired = amcCounts.expired || 0;
            const amcInvoiceCreated = amcCounts.invoice_created || 0;
            const amcInvoicePending = amcCounts.pending || 0;
            const amcTotalVal = amcVals.total || 0;
            const amcDraftVal = amcVals.draft || 0;
            const amcActiveVal = amcVals.active || 0;
            const amcExpiredVal = amcVals.expired || 0;
            const amcInvoiceCreatedVal = amcVals.invoice_created || 0;
            const amcInvoicePendingVal = amcVals.pending || 0;

            let productStockCount = 0;
            try {
                productStockCount = await this.ormService.searchCount("crm.product.stock", []);
            } catch (e) {
                productStockCount = 0;
            }
            const stockTotalVal = s.stock_total_val || 0;

            Object.assign(this.state, {
                exhibitionContacts, priorityLow, priorityMedium, priorityHigh,
                priorityLowVal, priorityMediumVal, priorityHighVal, meetingsThisMonth, upcomingEvents,
                leads, qualified, opportunity: opp,
                stageLead, stageContacted, stageTechDisc, stageQualified,
                stageOpportunity, stageQuotes, stageSent, stageNegotiation, stageOrderExp, stageWon,
                stageLeadVal, stageContactedVal, stageTechDiscVal, stageQualifiedVal,
                stageOpportunityVal, stageQuotesVal, stageSentVal, stageNegotiationVal, stageOrderExpVal, stageWonVal,
                pipelineTotalVal,
                quotes, quotesDraft, quotesSent, quotesNeg, quotesOrderExp, won, leadsTotal,
                invoiceCreated, invoiceCreatedVal, invoicePending, invoicePendingVal,
                customers, products, users, quoteRevenue, wonRevenue, monthlyRevenue, todayRevenue,
                equipmentTotal, equipmentActive, equipmentInactive, equipmentRepair,
                equipmentTotalVal, equipmentActiveVal, equipmentInactiveVal, equipmentRepairVal,
                ticketTotal, ticketOpen, ticketOngoing, ticketClosed,
                ticketTotalVal, ticketOpenVal, ticketOngoingVal, ticketClosedVal,
                amcTotal, amcDraft, amcActive, amcExpired,
                amcInvoiceCreated, amcInvoicePending,
                amcTotalVal, amcDraftVal, amcActiveVal, amcExpiredVal,
                amcInvoiceCreatedVal, amcInvoicePendingVal,
                productStockCount, stockTotalVal,
                canAccessQuickMenu, canViewLeadQuote, canViewCustomer, canViewProduct, canViewProductStock, canCreateProductStock, canEditProductStock, canDeleteProductStock, canViewExhibition, canViewEquipment, canViewTicket, canViewAmc, canViewUsers,
                canCreateCompany, canExport,
                complaintBreakdown: s.complaint_counts?.breakdown ?? 0,
                complaintPm: s.complaint_counts?.pm ?? 0,
                complaintFreeCall: s.complaint_counts?.free_call ?? 0,
                complaintInstallation: s.complaint_counts?.installation ?? 0,
                amcExpired: s.amc_renewals?.expired ?? this.state.amcExpired,
                amcExpiredVal: s.amc_renewals?.expired_val ?? this.state.amcExpiredVal,
                amcExpiring30: s.amc_renewals?.expiring_30 ?? this.state.amcExpiring30,
                amcExpiring30Val: s.amc_renewals?.expiring_30_val ?? this.state.amcExpiring30Val,
                amcExpiring60: s.amc_renewals?.expiring_60 ?? this.state.amcExpiring60,
                amcExpiring60Val: s.amc_renewals?.expiring_60_val ?? this.state.amcExpiring60Val,
                amcSecure: s.amc_renewals?.secure ?? this.state.amcSecure,
                amcSecureVal: s.amc_renewals?.secure_val ?? this.state.amcSecureVal,
                lowStockItems: s.low_stock_items !== undefined ? s.low_stock_items : this.state.lowStockItems,
                outOfStockCount: s.out_of_stock_count ?? 0,
                lowStockCount: s.low_stock_count ?? 0,
                totalRegisteredStock: s.total_registered_stock ?? 0,
                customSalesTrend: s.sales_trend || null,
                viewAsAccessibleUids: s.accessible_uids || [],
                viewAsLeadUids: s.lead_uids || null,
                viewAsEqUids: s.eq_uids || null,
                viewAsTicketUids: s.ticket_uids || null,
                viewAsAmcUids: s.amc_uids || null,
                viewAsScopes: {
                    lead: s.permissions?.scope_lead_quote,
                    equipment: s.permissions?.scope_equipment,
                    ticket: s.permissions?.scope_service_ticket,
                    amc: s.permissions?.scope_amc,
                },
                loading: false
            });

            // Customer Classification & Quote Discount Analytics for Dashboard Cards
            try {
                const [custRes, discRes] = await Promise.all([
                    rpc("/web/dataset/call_kw", {
                        model: "crm.lead",
                        method: "get_customer_classification_stats",
                        args: [activeUserId, activeIsAdmin, this.state.selectedCompanies],
                        kwargs: {},
                    }),
                    rpc("/web/dataset/call_kw", {
                        model: "crm.lead",
                        method: "get_quote_discount_analytics",
                        args: [activeUserId, activeIsAdmin, this.state.selectedCompanies],
                        kwargs: {},
                    }),
                ]);

                const matrixCounts = custRes.matrix_counts || custRes.counts || {};
                const matrixVals = custRes.matrix_values || custRes.won_values || {};
                const classifiedTotal = custRes.classified_count || 0;

                const matrixData = [
                    {
                        key: 'existing_existing',
                        name: 'Existing Customer – Existing Product',
                        count: matrixCounts.existing_existing || 0,
                        wonValue: matrixVals.existing_existing || 0,
                        percent: classifiedTotal > 0 ? Math.round(((matrixCounts.existing_existing || 0) / classifiedTotal) * 100) : 0,
                        colorClass: 'crm-quad-sky',
                    },
                    {
                        key: 'existing_new',
                        name: 'Existing Customer – New Product',
                        count: matrixCounts.existing_new || 0,
                        wonValue: matrixVals.existing_new || 0,
                        percent: classifiedTotal > 0 ? Math.round(((matrixCounts.existing_new || 0) / classifiedTotal) * 100) : 0,
                        colorClass: 'crm-quad-indigo',
                    },
                    {
                        key: 'new_existing',
                        name: 'New Customer – Existing Product',
                        count: matrixCounts.new_existing || 0,
                        wonValue: matrixVals.new_existing || 0,
                        percent: classifiedTotal > 0 ? Math.round(((matrixCounts.new_existing || 0) / classifiedTotal) * 100) : 0,
                        colorClass: 'crm-quad-emerald',
                    },
                    {
                        key: 'new_new',
                        name: 'New Customer – New Product',
                        count: matrixCounts.new_new || 0,
                        wonValue: matrixVals.new_new || 0,
                        percent: classifiedTotal > 0 ? Math.round(((matrixCounts.new_new || 0) / classifiedTotal) * 100) : 0,
                        colorClass: 'crm-quad-orange',
                    },
                ];

                const tiers = discRes.tiers || {
                    full_price: { count: 0, value: 0, discount: 0, pct: 0 },
                    small_disc: { count: 0, value: 0, discount: 0, pct: 0 },
                    med_disc: { count: 0, value: 0, discount: 0, pct: 0 },
                    heavy_disc: { count: 0, value: 0, discount: 0, pct: 0 },
                };
                const fp = tiers.full_price.pct || 0;
                const sm = tiers.small_disc.pct || 0;
                const md = tiers.med_disc.pct || 0;
                const p1 = fp;
                const p2 = p1 + sm;
                const p3 = p2 + md;
                const donutStyle = `background: conic-gradient(#0a347d 0% ${p1}%, #1d63b8 ${p1}% ${p2}%, #0ea5e9 ${p2}% ${p3}%, #7dd3fc ${p3}% 100%);`;

                Object.assign(this.state, {
                    custClassMatrix: matrixData,
                    totalPipelineLeads: custRes.total_pipeline || 0,
                    classifiedLeadsCount: custRes.classified_count || 0,
                    unclassifiedCount: custRes.unclassified_count || 0,
                    custClassTotalWon: custRes.total_won_val || 0,
                    quoteDiscount: {
                        totalQuotes: discRes.total_quotes || 0,
                        totalQuoteValue: discRes.total_quote_value || 0,
                        totalDiscountAmount: discRes.total_discount_amount || 0,
                        discountedQuotesCount: discRes.discounted_quotes_count || 0,
                        tiers: tiers,
                        donutStyle: donutStyle,
                    },
                });
            } catch (cardErr) {
                console.error("Dashboard Analytics Cards Load Error:", cardErr);
            }

        } catch (e) { console.log("Dashboard error:", e); }
        finally {
            this.state.loading = false;
            this.state.isReady = true;
        }
    }
    fmt(n) {
        if (!n) return "\u20B90";
        if (n >= 10000000) return "\u20B9" + (n / 10000000).toFixed(1) + "Cr";
        if (n >= 100000) return "\u20B9" + (n / 100000).toFixed(1) + "L";
        if (n >= 1000) return "\u20B9" + (n / 1000).toFixed(1) + "K";
        return "\u20B9" + n.toLocaleString('en-IN');
    }

    go(action) {
        if (typeof action === 'object' && action !== null) {
            action = { ...action };
            action.domain = action.domain ? [...action.domain] : [];
            action.context = action.context ? { ...action.context } : {};

            // Universal 'View As' Filtering: Applies to EVERY card and model!
            if (this.state.viewAsUserId) {
                const uid = this.state.viewAsUserId;
                const uids = (this.state.viewAsAccessibleUids && this.state.viewAsAccessibleUids.length)
                    ? this.state.viewAsAccessibleUids
                    : [uid];
                const scopes = this.state.viewAsScopes || {};
                const m = action.res_model;

                action.context = action.context || {};
                action.context.filter_employee_user_id = String(uid);

                if (['crm.lead', 'sale.order'].includes(m)) {
                    if (scopes.lead === 'none' || !this.state.canViewLeadQuote) {
                        action.domain.push(["id", "=", -1]);
                    } else if (scopes.lead !== 'all' && scopes.lead !== 'admin') {
                        const leadUids = (this.state.viewAsLeadUids && this.state.viewAsLeadUids.length) ? this.state.viewAsLeadUids : [uid];
                        // If user has access to multiple employees or subordinates, show all of them
                        action.domain.push("|", ["user_id", "in", leadUids], "&", ["user_id", "=", false], ["create_uid", "in", leadUids]);
                    }
                } else if (m === 'service.ticket') {
                    if (scopes.ticket !== 'all' && scopes.ticket !== 'admin') {
                        const ticketUids = (this.state.viewAsTicketUids && this.state.viewAsTicketUids.length) ? this.state.viewAsTicketUids : [uid];
                        action.domain.push("|", ["engineer_id", "in", ticketUids], ["create_uid", "in", ticketUids]);
                    }
                } else if (m === 'equipment.master') {
                    if (scopes.equipment !== 'all' && scopes.equipment !== 'admin') {
                        const eqUids = (this.state.viewAsEqUids && this.state.viewAsEqUids.length) ? this.state.viewAsEqUids : (this.state.viewAsAccessibleUids?.length ? this.state.viewAsAccessibleUids : [uid]);
                        action.domain.push(["create_uid", "in", eqUids]);
                    }
                } else if (m === 'amc.contract') {
                    if (scopes.amc !== 'all' && scopes.amc !== 'admin') {
                        const amcUids = (this.state.viewAsAmcUids && this.state.viewAsAmcUids.length) ? this.state.viewAsAmcUids : [uid];
                        action.domain.push(["create_uid", "in", amcUids]);
                    }
                } else if (m === 'exhibition.contact') {
                    // Exhibition contacts are shared or personal
                } else if (m === 'calendar.event') {
                    action.domain.push("|", ["user_id", "in", [uid]], ["partner_ids.user_ids", "in", [uid]]);
                }
            }
        }
        this.actionService.doAction(action, { clearBreadcrumbs: true });
    }
    openLeads() {
        if (!this.state.isAdmin && !this.state.canViewLeadQuote) {
            this.showAccessDenied("Leads & Pipeline");
            return;
        }
        const cd = this.state.selectedCompanies.length ? ["|", ["company_id", "=", false], ["company_id", "in", this.state.selectedCompanies]] : [];
        this.go({ type: "ir.actions.act_window", name: "Leads", res_model: "crm.lead", views: [[false, "list"], [false, "form"]], domain: [["active", "=", true], ["x_stage_sequence", "!=", 90], ...cd], context: { allowed_company_ids: this.state.selectedCompanies, search_default_assigned_to_me: 0, search_default_my_leads: 0 } });
    }
    openQuotes() {
        if (!this.state.isAdmin && !this.state.canViewLeadQuote) {
            this.showAccessDenied("Quotations & Deals");
            return;
        }
        const cd = this.state.selectedCompanies.length ? ["|", ["company_id", "=", false], ["company_id", "in", this.state.selectedCompanies]] : [];
        this.go({ type: "ir.actions.act_window", name: "Quotations", res_model: "sale.order", views: [[false, "list"], [false, "form"]], domain: [["x_quote_stage", "not in", ["won", "lost"]], ["state", "!=", "cancel"], ...cd], context: { allowed_company_ids: this.state.selectedCompanies, hide_invoice_status: true } });
    }
    openQuoteStage(stage) {
        if (!this.state.isAdmin && !this.state.canViewLeadQuote) {
            this.showAccessDenied("Quotations & Deals");
            return;
        }
        const cd = this.state.selectedCompanies.length ? ["|", ["company_id", "=", false], ["company_id", "in", this.state.selectedCompanies]] : [];
        const labels = {
            draft: "Quote",
            sent: "Sent",
            negotiation: "Negotiation",
            order_expected: "Order Expected",
            won: "Won"
        };

        const seqMap = {
            draft: 30,
            sent: 35,
            negotiation: 40,
            order_expected: 50,
            won: 90
        };
        const seq = seqMap[stage] || 30;
        let leadDomain = [["active", "=", true], ["x_stage_sequence", "=", seq]];
        if (seq !== 90) {
            leadDomain.push(["x_stage_sequence", "!=", 90]);
        }

        this.go({
            type: "ir.actions.act_window",
            name: (labels[stage] || stage) + " Leads & Deals",
            res_model: "crm.lead",
            views: [[false, "list"], [false, "form"]],
            domain: [...leadDomain, ...cd],
            context: {
                allowed_company_ids: this.state.selectedCompanies,
                is_quote_stage: true,
                default_stage_filter_val: String(seq),
            }
        });
    }

    openStage(ev) {
        if (!this.state.isAdmin && !this.state.canViewLeadQuote) {
            this.showAccessDenied("Leads & Pipeline");
            return;
        }
        const seq = parseInt(ev.currentTarget.dataset.seq || 0);
        const cd = this.state.selectedCompanies.length ? ["|", ["company_id", "=", false], ["company_id", "in", this.state.selectedCompanies]] : [];

        // Strict CRM lead stage: active only, not won, exact sequence match
        let leadDomain = [["active", "=", true], ["x_stage_sequence", "=", seq]];
        if (seq !== 90) {
            leadDomain.push(["x_stage_sequence", "!=", 90]);
        }

        const isQuote = seq >= 30;
        this.go({
            type: "ir.actions.act_window",
            name: "Pipeline Leads",
            res_model: "crm.lead",
            views: [[false, "list"], [false, "form"]],
            domain: [...leadDomain, ...cd],
            context: {
                allowed_company_ids: this.state.selectedCompanies,
                search_default_assigned_to_me: 0,
                search_default_my_leads: 0,
                is_quote_stage: isQuote,
                default_stage_filter_val: String(seq),
            }
        });
    }

    openContactCategories() { this.go({ type: "ir.actions.act_window", name: "Contact Categories", res_model: "exhibition.category", views: [[false, "list"], [false, "form"]] }); }
    openQuoteSeries() { this.go({ type: "ir.actions.act_window", name: "Quote Series", res_model: "ir.sequence", views: [[false, "list"], [false, "form"]], domain: [["code", "=", "sale.order"]], context: { active_test: false } }); }

    toggleOrgSubmenu(ev) { if (ev) { ev.stopPropagation(); } this.state.orgSubmenuOpen = !this.state.orgSubmenuOpen; }

    openRolesAndGroups(ev) {
        if (ev) { ev.preventDefault(); ev.stopPropagation(); }
        this.go({
            type: "ir.actions.act_window",
            name: "Roles & Permissions",
            res_model: "hr.job",
            views: [[false, "list"], [false, "form"]],
            domain: [],
            context: { active_test: false },
        });
    }

    openDepartments(ev) {
        if (ev) { ev.preventDefault(); ev.stopPropagation(); }
        this.go({
            type: "ir.actions.act_window",
            name: "Departments",
            res_model: "hr.department",
            views: [[false, "list"], [false, "form"]],
        });
    }

    openEmployeeTags(ev) {
        if (ev) { ev.preventDefault(); ev.stopPropagation(); }
        this.go({
            type: "ir.actions.act_window",
            name: "Employee Tags",
            res_model: "hr.employee.category",
            views: [[false, "list"], [false, "form"]],
        });
    }

    toggleSeriesSubmenu(ev) { if (ev) { ev.stopPropagation(); } this.state.seriesSubmenuOpen = !this.state.seriesSubmenuOpen; }

    openAmcSeries() { this.go({ type: "ir.actions.act_window", name: "AMC Numbering Series", res_model: "ir.sequence", views: [[false, "list"], [false, "form"]], domain: [["code", "=", "amc.contract"]], context: { default_code: "amc.contract", default_name: "AMC Series", default_company_id: false } }); }
    openVoucherSeries() { this.go({ type: "ir.actions.act_window", name: "Voucher ID Format", res_model: "ir.sequence", views: [[false, "list"], [false, "form"]], domain: [["code", "in", ["service.ticket.voucher.seq", "general.voucher.seq", "shared.voucher.seq"]]], context: { voucher_sequence_mode: true, default_voucher_sequence_type: "ticket", default_code: "service.ticket.voucher.seq", default_padding: 4, default_company_id: false } }); }
    openTerms() { this.actionService.doAction({ type: 'ir.actions.act_window', name: 'Terms & Conditions', res_model: 'sale.terms.condition', view_mode: 'list,form', views: [[false, 'list'], [false, 'form']] }); }
    openEmailTemplates(ev) {
        if (ev) { ev.preventDefault(); ev.stopPropagation(); }
        if (!this.state.isAdmin) {
            this.showAccessDenied("Email Templates");
            return;
        }
        this.go({
            type: "ir.actions.act_window",
            name: "Email Templates",
            res_model: "auth.email.template",
            views: [[false, "list"], [false, "form"]],
            context: { create: false, delete: false },
        });
    }
    openEmailLogs(ev) {
        if (ev) { ev.preventDefault(); ev.stopPropagation(); }
        this.actionService.doAction("custom_crm_extended.action_crm_system_mail_logs");
    }
    openContacts() {
        if (!this.state.isAdmin && !this.state.canViewCustomer) {
            this.showAccessDenied("Customer Records");
            return;
        }
        this.go({
            type: "ir.actions.act_window",
            name: "Customers",
            res_model: "res.partner",
            views: [[false, "list"], [false, "form"]],
            domain: [["is_company", "=", true]],
        });
    }
    openCompanies() {
        if (!this.state.isAdmin && !this.state.canCreateCompany) {
            this.showAccessDenied("Companies");
            return;
        }
        this.go({
            type: "ir.actions.act_window",
            name: "Companies",
            res_model: "res.company",
            views: [[false, "list"], [false, "form"]]
        });
    }
    openProducts() {
        if (!this.state.isAdmin && !this.state.canViewProduct) {
            this.showAccessDenied("Products");
            return;
        }
        this.go({ type: "ir.actions.act_window", name: "Products", res_model: "product.template", views: [[false, "list"], [false, "form"]] });
    }
    openUsers(ev) {
        if (ev) { ev.preventDefault(); ev.stopPropagation(); }
        this.actionService.doAction("base.action_res_users");
    }
    openWon() {
        if (!this.state.isAdmin && !this.state.canViewLeadQuote) {
            this.showAccessDenied("Quotations & Deals");
            return;
        }
        const cd = this.state.selectedCompanies.length ? ["|", ["company_id", "=", false], ["company_id", "in", this.state.selectedCompanies]] : [];
        this.go({
            type: "ir.actions.act_window",
            name: "Won Deals",
            res_model: "crm.lead",
            views: [[false, "list"], [false, "form"]],
            domain: [["active", "=", true], ["x_stage_sequence", "=", 90], ...cd],
            context: {
                allowed_company_ids: this.state.selectedCompanies,
                search_default_assigned_to_me: 0,
                search_default_my_leads: 0,
            }
        });
    }

    openAllPipelineLeads() {
        if (!this.state.isAdmin && !this.state.canViewLeadQuote) {
            this.showAccessDenied("Leads & Pipeline");
            return;
        }
        const cd = this.state.selectedCompanies.length ? ["|", ["company_id", "=", false], ["company_id", "in", this.state.selectedCompanies]] : [];
        this.go({
            type: "ir.actions.act_window",
            name: "All Pipeline Leads",
            res_model: "crm.lead",
            views: [[false, "list"], [false, "form"]],
            domain: [["active", "=", true], ...cd],
            context: {
                allowed_company_ids: this.state.selectedCompanies,
                from_total_pipeline: true,
                search_default_assigned_to_me: 0,
                search_default_my_leads: 0,
            }
        });
    }

    openEquipment() {
        if (!this.state.isAdmin && !this.state.canViewEquipment) {
            this.showAccessDenied("Equipment Master");
            return;
        }
        this.openEquipmentList([], "All Equipment");
    }

    openEquipmentList(domain = [], name = "Equipment Master") {
        if (!this.state.isAdmin && !this.state.canViewEquipment) {
            this.showAccessDenied("Equipment Master");
            return;
        }
        const cd = this.state.selectedCompanies.length
            ? ["|", ["company_id", "=", false], ["company_id", "in", this.state.selectedCompanies]]
            : [];
        this.go({
            type: "ir.actions.act_window",
            name: name,
            res_model: "equipment.master",
            views: [[false, "list"], [false, "form"]],
            domain: [...domain, ...cd],
            context: { allowed_company_ids: this.state.selectedCompanies },
        });
    }

    openServiceTickets() {
        if (!this.state.isAdmin && !this.state.canViewTicket) {
            this.showAccessDenied("Service Tickets");
            return;
        }
        this.openServiceTicketList([], "All Service Tickets");
    }

    openServiceTicketList(domain = [], name = "Service Tickets") {
        if (!this.state.isAdmin && !this.state.canViewTicket) {
            this.showAccessDenied("Service Tickets");
            return;
        }
        const cd = this.state.selectedCompanies.length
            ? ["|", ["company_id", "=", false], ["company_id", "in", this.state.selectedCompanies]]
            : [];
        this.go({
            type: "ir.actions.act_window",
            name: name,
            res_model: "service.ticket",
            views: [[false, "list"], [false, "form"]],
            domain: [...domain, ...cd],
            context: { allowed_company_ids: this.state.selectedCompanies },
        });
    }

    openEquipmentMaster() {
        if (!this.state.isAdmin && !this.state.canViewEquipment) {
            this.showAccessDenied("Equipment Master");
            return;
        }
        this.actionService.doAction({
            type: "ir.actions.act_window",
            name: "Equipment Master Creation",
            res_model: "equipment.master.wizard",
            view_mode: "form",
            views: [[false, "form"]],
            target: "new",
            context: { default_step: 1 },
        });
    }

    newServiceTicket() {
        if (!this.state.isAdmin && !this.state.canViewTicket) {
            this.showAccessDenied("Service Tickets");
            return;
        }
        this.actionService.doAction({
            type: "ir.actions.act_window",
            name: "Service Ticket Creation",
            res_model: "service.ticket.wizard",
            view_mode: "form",
            views: [[false, "form"]],
            target: "new",
            context: { default_step: 1 },
        });
    }

    assignTaskComingSoon(ev) {
        if (ev && (ev.ctrlKey || ev.altKey || ev.shiftKey)) {
            this.openAssignTaskWizard();
            return;
        }
        this.showToast("Assign Task feature is coming soon!");
    }

    openAssignTaskWizard() {
        this.go({
            type: "ir.actions.act_window",
            name: "Assign Work",
            res_model: "crm.task.assign.wizard",
            views: [[false, "form"]],
            target: "new",
        });
    }

    openInsightsComingSoon() {
        this.actionService.doAction("crm_analytics_dashboard");
    }

    async openViewAsModal() {
        this.state.userDropdownOpen = false;
        this.state.selectedViewAsId = null;
        this.state.viewAsDropdownOpen = false;
        try {
            // Exclude current logged in user
            const excludeIds = [user.userId];
            const users = await rpc("/web/dataset/call_kw", {
                model: "res.users",
                method: "search_read",
                args: [[
                    ["active", "=", true],
                    ["share", "=", false],
                    ["id", "not in", excludeIds]
                ]],
                kwargs: { fields: ["id", "name"], limit: 100, order: "name asc" }
            });
            this.state.internalUsers = (users || []).filter(u =>
                u.id !== user.userId && u.name.toLowerCase() !== "administrator"
            );
            this.state.selectedViewAsId = null;
            this.state.viewAsModalOpen = true;
        } catch (e) { }
    }

    closeViewAsModal() {
        this.state.viewAsModalOpen = false;
    }

    onViewAsSelect(ev) {
        this.state.selectedViewAsId = parseInt(ev.target.value, 10);
    }

    async applyViewAs() {
        if (!this.state.selectedViewAsId) return;
        const u = this.state.internalUsers.find(x => x.id === this.state.selectedViewAsId);
        if (!u) return;
        this.state.viewAsUserId = u.id;
        this.state.viewAsUserName = u.name;
        this.state.viewAsModalOpen = false;
        this.state.isAdmin = false;
        this._cachedViewAsPartnerId = null;
        this._cachedViewAsUserId = null;
        try {
            sessionStorage.setItem("crm_view_as_uid", String(u.id));
            sessionStorage.setItem("crm_view_as_uname", u.name);
            localStorage.removeItem("crm_view_as_uid");
            localStorage.removeItem("crm_view_as_uname");
        } catch (e) { }
        this.showToast("Now viewing dashboard as " + u.name);
        await this.checkAdminStatus();
        await this.loadStats();
        await this.loadSalesTrendRange(this.state.salesRangeMonths || 6);
        await this.loadNotifCount();
    }

    async exitViewAs() {
        this.state.viewAsUserId = null;
        this.state.viewAsUserName = "";
        this.state.selectedViewAsId = null;
        this.state.isAdmin = Boolean(user.isAdmin);
        this._cachedViewAsPartnerId = null;
        this._cachedViewAsUserId = null;
        try {
            sessionStorage.removeItem("crm_view_as_uid");
            sessionStorage.removeItem("crm_view_as_uname");
            localStorage.removeItem("crm_view_as_uid");
            localStorage.removeItem("crm_view_as_uname");
        } catch (e) { }
        this.showToast("Returned to Administrator view");
        await this.checkAdminStatus();
        await this.loadStats();
        await this.loadSalesTrendRange(this.state.salesRangeMonths || 6);
        await this.loadNotifCount();
    }

    async openMyPreferences() {
        this.state.userDropdownOpen = false;
        this.state.profileActiveTab = "contact";
        this.state.profileLoading = true;
        this.state.profileModalOpen = true;

        const currentUid = this.state.viewAsUserId || user.userId;
        try {
            const data = await rpc("/web/dataset/call_kw", {
                model: "res.users",
                method: "get_my_profile_data",
                args: [],
                kwargs: { user_id: currentUid },
            });

            if (data) {
                this.state.profileData = {
                    ...this.state.profileData,
                    ...data,
                };
            }
        } catch (err) {
            console.error("Error loading profile:", err);
            this.showToast("Failed to load profile details.");
        } finally {
            this.state.profileLoading = false;
        }
    }

    closeMyProfileModal() {
        this.state.profileModalOpen = false;
    }

    setProfileTab(tab) {
        this.state.profileActiveTab = tab;
    }

    async saveMyProfile() {
        this.state.profileSaving = true;
        try {
            const p = this.state.profileData;
            const currentUid = this.state.viewAsUserId || user.userId;

            const res = await rpc("/web/dataset/call_kw", {
                model: "res.users",
                method: "save_my_profile_data",
                args: [{
                    name: p.name,
                    login: p.login,
                    email: p.email,
                    phone: p.phone,
                    mobile: p.mobile,
                }],
                kwargs: { user_id: currentUid },
            });

            if (res && res.success === false) {
                this.showToast(res.error || "Failed to update profile.");
                return;
            }

            this.state.userName = p.name;
            this.showToast("Profile updated successfully!");
            this.closeMyProfileModal();
        } catch (err) {
            console.error("Error saving profile:", err);
            const msg = err?.data?.message || err?.message || "Failed to update profile.";
            this.showToast(msg);
        } finally {
            this.state.profileSaving = false;
        }
    }

    openChangePasswordModal() {
        this.state.userDropdownOpen = false;
        this.state.oldPassword = "";
        this.state.newPassword = "";
        this.state.confirmPassword = "";
        this.state.passwordError = "";
        this.state.passwordLoading = false;
        this.state.showOldPassword = false;
        this.state.showNewPassword = false;
        this.state.showConfirmPassword = false;
        this.state.passwordModalOpen = true;
    }

    closeChangePasswordModal() {
        this.state.passwordModalOpen = false;
        this.state.oldPassword = "";
        this.state.newPassword = "";
        this.state.confirmPassword = "";
        this.state.passwordError = "";
        this.state.passwordLoading = false;
    }

    toggleShowOldPassword() {
        this.state.showOldPassword = !this.state.showOldPassword;
    }

    toggleShowNewPassword() {
        this.state.showNewPassword = !this.state.showNewPassword;
    }

    toggleShowConfirmPassword() {
        this.state.showConfirmPassword = !this.state.showConfirmPassword;
    }

    async submitChangePassword() {
        this.state.passwordError = "";
        const oldP = (this.state.oldPassword || "").trim();
        const newP = (this.state.newPassword || "").trim();
        const confP = (this.state.confirmPassword || "").trim();

        if (!oldP) {
            this.state.passwordError = "Please enter your current password.";
            return;
        }
        if (!newP) {
            this.state.passwordError = "Please enter a new password.";
            return;
        }
        if (newP.length < 4) {
            this.state.passwordError = "New password must be at least 4 characters.";
            return;
        }
        if (newP !== confP) {
            this.state.passwordError = "New password and Confirm password do not match.";
            return;
        }

        this.state.passwordLoading = true;
        try {
            const res = await rpc("/web/dataset/call_kw", {
                model: "res.users",
                method: "action_change_own_password",
                args: [oldP, newP, confP],
                kwargs: {},
            });

            this.state.passwordLoading = false;
            if (res && res.success) {
                this.closeChangePasswordModal();
                this.showToast(res.message || "Password changed successfully!");
            } else {
                this.state.passwordError = (res && res.message) ? res.message : "Failed to change password.";
            }
        } catch (err) {
            this.state.passwordLoading = false;
            const errMsg = err?.data?.message || err?.message || "An unexpected error occurred.";
            this.state.passwordError = errMsg;
        }
    }

    toggleMobileSearch() {
        this.state.mobileSearchOpen = !this.state.mobileSearchOpen;
        if (this.state.mobileSearchOpen) {
            setTimeout(() => {
                const inp = document.querySelector(".crm-mobile-search-input");
                if (inp) inp.focus();
            }, 100);
        } else {
            this.state.searchQuery = "";
            this.state.searchResults = [];
            this.state.searchOpen = false;
        }
    }

    openSearchResult(item) {
        this.state.searchOpen = false;
        this.state.mobileSearchOpen = false;
        this.state.searchQuery = "";
        this.state.searchResults = [];

        // If user was clicked, open the Assign Task modal!
        if (item.type === 'User' || item.model === 'res.users') {
            this.state.selectedUser = item;
            this.state.taskTitle = "";
            this.state.taskNote = "";
            this.state.taskDialogOpen = true;
            return;
        }

        // Otherwise (Customer, Lead, AMC, etc.) open its form view
        if (item.model && item.id) {
            this.actionService.doAction({
                type: "ir.actions.act_window",
                res_model: item.model,
                res_id: item.id,
                views: [[false, "form"]],
                target: "current",
            });
        }
    }


    createAmc() {
        if (!this.state.isAdmin && !this.state.canViewAmc) {
            this.showAccessDenied("AMC Contracts");
            return;
        }
        this.actionService.doAction({
            type: "ir.actions.act_window",
            name: "New AMC Contract",
            res_model: "amc.contract",
            view_mode: "list,form",
            views: [[false, "form"], [false, "list"]],
            target: "current",
        });
    }

    openAmcContracts() {
        if (!this.state.isAdmin && !this.state.canViewAmc) {
            this.showAccessDenied("AMC Contracts");
            return;
        }
        this.openAmcList([], "All AMC Contracts");
    }

    toggleAmcViewMode(ev) {
        if (ev) {
            ev.stopPropagation();
            ev.preventDefault();
        }
        this.state.amcViewMode = this.state.amcViewMode === 'invoice' ? 'contract' : 'invoice';
    }

    openAmcList(domain = [], title = "AMC Contracts") {
        if (!this.state.isAdmin && !this.state.canViewAmc) {
            this.showAccessDenied("AMC Contracts");
            return;
        }
        const amcCompDomain = this.state.selectedCompanies.length
            ? ["|", ["company_id", "=", false], ["company_id", "in", this.state.selectedCompanies]]
            : [];
        this.go({
            type: "ir.actions.act_window",
            name: title,
            res_model: "amc.contract",
            view_mode: "list,form",
            views: [[false, "list"], [false, "form"]],
            domain: [...amcCompDomain, ...domain],
            target: "current",
        });
    }

    openInvoiceCreated() {
        if (!this.state.isAdmin && !this.state.canViewLeadQuote) {
            this.showAccessDenied("Quotations & Deals");
            return;
        }
        const cd = this.state.selectedCompanies.length
            ? ["|", ["company_id", "=", false], ["company_id", "in", this.state.selectedCompanies]]
            : [];
        this.go({
            type: "ir.actions.act_window",
            name: "Invoiced Orders",
            res_model: "sale.order",
            views: [[false, "list"], [false, "form"]],
            domain: [["x_quote_stage", "=", "won"], ["amount_total", ">", 0], ["x_invoice_date", "!=", false], ...cd],
            context: { allowed_company_ids: this.state.selectedCompanies }
        });
    }

    openInvoicePending() {
        if (!this.state.isAdmin && !this.state.canViewLeadQuote) {
            this.showAccessDenied("Quotations & Deals");
            return;
        }
        const cd = this.state.selectedCompanies.length
            ? ["|", ["company_id", "=", false], ["company_id", "in", this.state.selectedCompanies]]
            : [];
        this.go({
            type: "ir.actions.act_window",
            name: "Invoice Pending Orders",
            res_model: "sale.order",
            views: [[false, "list"], [false, "form"]],
            domain: [["x_quote_stage", "=", "won"], ["state", "!=", "cancel"], ["x_invoice_date", "=", false], ...cd],
            context: { allowed_company_ids: this.state.selectedCompanies }
        });
    }

    async newLead() {
        if (!this.state.isAdmin && !this.state.canViewLeadQuote) {
            this.showAccessDenied("Leads & Pipeline");
            return;
        }
        const selected = this.state.selectedCompanies;
        const companyId = (selected && selected.length === 1) ? selected[0] : user.activeCompanies[0].id;
        const wizardId = await this.ormService.create("crm.lead.wizard", [{ company_id: companyId, step: 1 }]);
        this.go({ type: "ir.actions.act_window", res_model: "crm.lead.wizard", res_id: wizardId[0], views: [[false, "form"]], target: "new", name: "Lead Creation" });
    }
    openExhibition() {
        if (!this.state.isAdmin && !this.state.canViewExhibition) {
            this.showAccessDenied("Exhibition Database");
            return;
        }
        this.go({ type: "ir.actions.act_window", name: "Exhibition Contacts", res_model: "exhibition.contact", views: [[false, "list"], [false, "form"]] });
    }
    openMeetings() { const now = new Date(); const start = new Date(now.getFullYear(), now.getMonth(), 1); const end = new Date(now.getFullYear(), now.getMonth() + 1, 0, 23, 59, 59); const fmt = (d) => d.toISOString().slice(0, 19).replace('T', ' '); this.go({ type: "ir.actions.act_window", name: "Meetings This Month", res_model: "calendar.event", views: [[false, "list"], [false, "form"], [false, "calendar"]], domain: [["start", ">=", fmt(start)], ["start", "<=", fmt(end)]] }); }
    openUpcomingEvents() { const now = new Date(); const end = new Date(now.getFullYear(), now.getMonth() + 1, 0, 23, 59, 59); const fmt = (d) => d.toISOString().slice(0, 19).replace('T', ' '); this.go({ type: "ir.actions.act_window", name: "Upcoming Events", res_model: "calendar.event", views: [[false, "list"], [false, "form"], [false, "calendar"]], domain: [["start", ">=", fmt(now)], ["start", "<=", fmt(end)]] }); }
    openLeadPriorityFilter(level) {
        if (!this.state.isAdmin && !this.state.canViewLeadQuote) {
            this.showAccessDenied("Leads & Pipeline");
            return;
        }
        const cd = this.state.selectedCompanies.length ? ["|", ["company_id", "=", false], ["company_id", "in", this.state.selectedCompanies]] : [];
        const labels = { high: "High", medium: "Medium", low: "Low" };
        this.go({
            type: "ir.actions.act_window",
            name: (labels[level] || level) + " Priority Leads",
            res_model: "crm.lead",
            views: [[false, "list"], [false, "form"]],
            domain: [["active", "=", true], ["x_lead_priority", "=", level], ["x_stage_sequence", "<", 30], ...cd],
            context: { default_x_lead_priority: level, allowed_company_ids: this.state.selectedCompanies }
        });
    }
    newQuote() { this.go({ type: "ir.actions.act_window", name: "New Quotation", res_model: "sale.order", views: [[false, "form"]], target: "current" }); }
    async onSearchInput(ev) {
        const q = ev.target.value;
        this.state.searchQuery = q;
        if (q.length < 2) { this.state.searchResults = []; this.state.searchOpen = false; return; }
        try {
            const res = await rpc("/web/dataset/call_kw", { model: "res.users", method: "search_read", args: [[["active", "=", true], ["share", "=", false], ["name", "ilike", q]]], kwargs: { fields: ["id", "name", "email", "partner_id"], limit: 10 } });
            this.state.searchResults = res || [];
            this.state.searchOpen = true;
        } catch (e) { this.state.searchResults = []; }
    }
    openTaskDialog(u) { this.state.selectedUser = u; this.state.taskTitle = ""; this.state.taskNote = ""; this.state.taskDialogOpen = true; this.state.searchOpen = false; this.state.searchQuery = ""; }
    closeTaskDialog() { this.state.taskDialogOpen = false; this.state.selectedUser = null; }

    toggleMobileSearch() {
        this.state.mobileSearchOpen = !this.state.mobileSearchOpen;
        if (!this.state.mobileSearchOpen) {
            this.state.searchResults = [];
            this.state.searchQuery = "";
            this.state.searchOpen = false;
        }
    }

    openSearchResult(item) {
        this.state.mobileSearchOpen = false;
        this.openTaskDialog(item);
    }

    async assignTask() {
        if (!this.state.selectedUser) {
            this.showToast("Please select a team member to assign the task to.");
            return;
        }
        if (!this.state.taskTitle || !this.state.taskTitle.trim()) {
            this.showToast("Please enter a task title.");
            return;
        }

        this.state.taskSubmitting = true;
        try {
            let attachmentIds = [];
            // If attachment is uploaded, save it to ir.attachment
            if (this.state.taskAttachmentName && this.state.taskAttachmentData) {
                try {
                    const attId = await rpc("/web/dataset/call_kw", {
                        model: "ir.attachment",
                        method: "create",
                        args: [{
                            name: this.state.taskAttachmentName,
                            datas: this.state.taskAttachmentData,
                            res_model: "mail.activity",
                            res_id: 0,
                            type: "binary",
                        }],
                        kwargs: {},
                    });
                    if (attId) attachmentIds.push(attId);
                } catch (attErr) {
                    console.error("Attachment upload error:", attErr);
                }
            }

            const deadline = this.state.taskDeadline || new Date().toISOString().split('T')[0];

            // Call backend sudo method to ensure task activity and notification are created
            const assignRes = await rpc("/web/dataset/call_kw", {
                model: "res.users",
                method: "assign_team_task",
                args: [this.state.selectedUser.id, this.state.taskTitle.trim()],
                kwargs: {
                    note: this.state.taskNote ? this.state.taskNote.trim() : "",
                    deadline: deadline,
                    attachment_name: this.state.taskAttachmentName || "",
                    attachment_data: this.state.taskAttachmentData || "",
                },
            });

            if (assignRes && assignRes.success === false) {
                console.warn("Backend assign warning:", assignRes.error);
                this.showToast("Failed to assign task: " + (assignRes.error || "Unknown error"));
                return;
            }

            this.showToast("Task assigned to " + this.state.selectedUser.name);
            this.closeTaskDialog();
        } catch (e) {
            console.error("Assign task error:", e);
            const errStr = e?.data?.message || e?.message || "Server Error";
            this.showToast("Error: " + errStr);
        } finally {
            this.state.taskSubmitting = false;
        }
    }

    showAccessDenied(moduleName = "") {
        this.state.accessModalModule = moduleName;
        this.state.accessModalOpen = true;
    }

    closeAccessModal() {
        this.state.accessModalOpen = false;
        this.state.accessModalModule = "";
    }

    showToast(msg) {
        const toast = document.createElement('div');
        toast.className = 'crm-floating-toast';
        toast.innerText = msg;
        document.body.appendChild(toast);
        setTimeout(() => {
            toast.classList.add('hide');
            setTimeout(() => toast.remove(), 300);
        }, 3200);
    }
    async _getCurrentPartnerId() {
        if (this.state.viewAsUserId) {
            if (this._cachedViewAsPartnerId && this._cachedViewAsUserId === this.state.viewAsUserId) {
                return this._cachedViewAsPartnerId;
            }
            try {
                const uData = await rpc("/web/dataset/call_kw", {
                    model: "res.users",
                    method: "read",
                    args: [[this.state.viewAsUserId], ['partner_id']],
                    kwargs: {}
                });
                if (uData && uData.length && uData[0].partner_id) {
                    this._cachedViewAsUserId = this.state.viewAsUserId;
                    this._cachedViewAsPartnerId = uData[0].partner_id[0];
                    return this._cachedViewAsPartnerId;
                }
            } catch (e) {
                console.error("Failed to get viewAs partnerId:", e);
            }
        }
        if (this._cachedPartnerId) return this._cachedPartnerId;
        if (user.partnerId) {
            this._cachedPartnerId = user.partnerId;
            return this._cachedPartnerId;
        }
        try {
            const uid = user.userId;
            const uData = await rpc("/web/dataset/call_kw", {
                model: "res.users",
                method: "read",
                args: [[uid], ['partner_id']],
                kwargs: {}
            });
            if (uData && uData.length && uData[0].partner_id) {
                this._cachedPartnerId = uData[0].partner_id[0];
                return this._cachedPartnerId;
            }
        } catch (e) {
            console.error("Failed to get partnerId:", e);
        }
        return 0;
    }
    async loadNotifCount() {
        try {
            const dismissedIds = JSON.parse(localStorage.getItem('crm_dismissed_notifs') || '[]');
            const readIds = JSON.parse(localStorage.getItem('crm_read_notifs') || '[]');
            const partnerId = await this._getCurrentPartnerId();
            const uid = this.state.viewAsUserId || user.userId;
            let activeMessages = [];

            if (partnerId) {
                try {
                    const messages = await rpc('/web/dataset/call_kw', {
                        model: 'mail.message',
                        method: 'search_read',
                        args: [[['partner_ids', 'in', [partnerId]]]],
                        kwargs: { fields: ['id', 'model', 'author_id', 'subject', 'body'], limit: 50, order: 'date desc' }
                    }, { silent: true });
                    activeMessages = (messages || []).filter(m => {
                        if (dismissedIds.includes(m.id)) return false;
                        if (m.model === 'crm.task.management' && m.author_id && m.author_id[0] === partnerId) {
                            return false;
                        }
                        return true;
                    });
                } catch (mErr) { }
            }

            // Also check crm.notification table
            let crmNotifs = [];
            if (uid) {
                try {
                    crmNotifs = await rpc('/web/dataset/call_kw', {
                        model: 'crm.notification',
                        method: 'search_read',
                        args: [[['user_id', '=', uid], ['state', '=', 'unread']]],
                        kwargs: { fields: ['id', 'name', 'summary', 'category', 'sender_id', 'date', 'res_model', 'res_id', 'record_ref_name'], limit: 50, order: 'date desc' }
                    }, { silent: true }) || [];
                    crmNotifs = crmNotifs.filter(cn => !dismissedIds.includes('crm_' + cn.id));
                } catch (cnErr) { }
            }

            const unreadMailCount = activeMessages.filter(m => !readIds.includes(m.id)).length;
            const unreadCrmCount = crmNotifs.length;
            const totalUnread = unreadMailCount + unreadCrmCount;

            // Toast trigger for new unread notifications on polling
            if (!this._knownNotifKeys) {
                this._knownNotifKeys = new Set();
                activeMessages.forEach(m => this._knownNotifKeys.add('mail_' + m.id));
                crmNotifs.forEach(cn => this._knownNotifKeys.add('crm_' + cn.id));
            } else {
                for (const cn of crmNotifs) {
                    const k = 'crm_' + cn.id;
                    if (!this._knownNotifKeys.has(k)) {
                        this._knownNotifKeys.add(k);
                        const msg = cn.summary || cn.name;
                        this.showToast(`${cn.name}: ${msg}`);
                        if (this.notification && typeof this.notification.add === 'function') {
                            this.notification.add(msg, { title: cn.name, type: 'info' });
                        }
                    }
                }
                for (const m of activeMessages) {
                    const k = 'mail_' + m.id;
                    if (!this._knownNotifKeys.has(k) && !readIds.includes(m.id)) {
                        this._knownNotifKeys.add(k);
                        const t = m.subject || 'New Notification';
                        this.showToast(t);
                    }
                }
            }

            this.state.notifCount = totalUnread;
        } catch (e) { this.state.notifCount = 0; }
    }
    async toggleNotifications() {
        this.state.notifOpen = !this.state.notifOpen;
        if (this.state.notifOpen) {
            try {
                const partnerId = await this._getCurrentPartnerId();
                const dismissedIds = JSON.parse(localStorage.getItem('crm_dismissed_notifs') || '[]');
                let messages = [];
                if (partnerId) {
                    messages = await rpc('/web/dataset/call_kw', {
                        model: 'mail.message',
                        method: 'search_read',
                        args: [[['partner_ids', 'in', [partnerId]]]],
                        kwargs: { fields: ['id', 'record_name', 'body', 'date', 'res_id', 'model', 'author_id', 'subject'], limit: 50, order: 'date desc' }
                    });
                }
                // Exclude dismissed AND self-authored task assignment notifications
                let activeMessages = messages.filter(m => {
                    if (dismissedIds.includes(m.id)) return false;
                    if (m.model === 'crm.task.management' && m.author_id && m.author_id[0] === partnerId) {
                        return false;
                    }
                    return true;
                });

                // Verify that task-related notifications still have existing tasks
                const taskMessages = activeMessages.filter(m => m.model === 'crm.task.management' && m.res_id);
                if (taskMessages.length > 0) {
                    const taskIds = Array.from(new Set(taskMessages.map(m => m.res_id)));
                    try {
                        const existingTasks = await rpc('/web/dataset/call_kw', {
                            model: 'crm.task.management',
                            method: 'search_read',
                            args: [[['id', 'in', taskIds]]],
                            kwargs: { fields: ['id'] },
                        });
                        const existingIds = new Set((existingTasks || []).map(t => t.id));
                        activeMessages = activeMessages.filter(m => {
                            if (m.model === 'crm.task.management' && m.res_id) {
                                return existingIds.has(m.res_id);
                            }
                            return true;
                        });
                    } catch (err) {
                        // Keep activeMessages on error
                    }
                }

                // 2. Also query crm.notification table
                const uid = this.state.viewAsUserId || user.userId;
                let crmCards = [];
                if (uid) {
                    try {
                        const crmNotifs = await rpc('/web/dataset/call_kw', {
                            model: 'crm.notification',
                            method: 'search_read',
                            args: [[['user_id', '=', uid]]],
                            kwargs: { fields: ['id', 'name', 'summary', 'category', 'sender_id', 'date', 'res_model', 'res_id', 'record_ref_name'], limit: 30, order: 'date desc' }
                        }) || [];
                        const filteredCrm = crmNotifs.filter(cn => !dismissedIds.includes('crm_' + cn.id));
                        crmCards = filteredCrm.map(cn => {
                            let icon = 'fa fa-wrench';
                            let modalTitle = cn.name || 'Service Ticket Assigned';
                            let topLabel = 'TICKET TITLE & COMPLAINT';
                            let leftLabel = 'ASSIGNED BY';
                            let rightLabel = 'SCHEDULE';
                            let bottomLabel = 'PROBLEM DESCRIPTION';
                            let actionBtnLabel = 'Open Ticket';

                            if (cn.category === 'task') {
                                icon = 'fa fa-tasks';
                                topLabel = 'TASK TITLE';
                                modalTitle = 'Task Assigned';
                                bottomLabel = 'INSTRUCTIONS';
                                actionBtnLabel = 'Open Task';
                            } else if (cn.category === 'lead') {
                                icon = 'fa fa-briefcase';
                                topLabel = 'LEAD TITLE';
                                modalTitle = 'Lead Assigned';
                                bottomLabel = 'INQUIRY DETAILS';
                                actionBtnLabel = 'Open Lead';
                            } else if (cn.category === 'voucher') {
                                icon = 'fa fa-file-text-o';
                                topLabel = 'VOUCHER';
                                modalTitle = 'Expense Voucher';
                                bottomLabel = 'DETAILS';
                                actionBtnLabel = 'Open Voucher';
                            }

                            return {
                                id: 'crm_' + cn.id,
                                res_id: cn.res_id,
                                model: cn.res_model || 'service.ticket',
                                sender: (cn.sender_id && cn.sender_id[1]) ? cn.sender_id[1].replace(/\s*\(.*?\)\s*/g, '').trim() : 'Administrator',
                                task_title: cn.record_ref_name || cn.name,
                                task_note: cn.summary || '',
                                attachment_name: '',
                                attachment_ids: [],
                                date: cn.date ? cn.date.substring(0, 16) : '',
                                icon: icon,
                                modalTitle: modalTitle,
                                topLabel: topLabel,
                                leftLabel: leftLabel,
                                rightLabel: rightLabel,
                                bottomLabel: bottomLabel,
                                actionBtnLabel: actionBtnLabel
                            };
                        });
                    } catch (cnErr) { }
                }

                activeMessages = activeMessages.slice(0, 10);
                const readIds = JSON.parse(localStorage.getItem('crm_read_notifs') || '[]');
                const newReadIds = Array.from(new Set([...readIds, ...activeMessages.map(m => m.id)]));
                localStorage.setItem('crm_read_notifs', JSON.stringify(newReadIds));
                this.state.notifCount = 0;
                const mailCards = activeMessages.map(m => {
                    const decodeHtml = (str) => {
                        if (!str) return '';
                        let text = String(str);
                        for (let i = 0; i < 3; i++) {
                            if (!text.includes('&')) break;
                            const txt = document.createElement("textarea");
                            txt.innerHTML = text;
                            text = txt.value;
                        }
                        text = text.replace(/<[^>]+>/g, ' ');
                        return text.replace(/\s+/g, ' ').trim();
                    };

                    let senderName = '';
                    if (m.author_id && m.author_id[1]) {
                        senderName = m.author_id[1].replace(/\s*\(.*?\)\s*/g, '').trim();
                    }

                    let rawCleanBody = decodeHtml(m.body);

                    let taskTitle = m.record_name ? m.record_name.trim() : (m.subject ? m.subject.trim() : '');
                    if (!taskTitle) {
                        const mTitle = rawCleanBody.match(/(?:New Task|Ticket Assigned|Lead Assigned|Voucher Approval|Voucher Approved|Voucher Rejected):\s*([^\n.]+)/i);
                        if (mTitle && mTitle[1]) taskTitle = mTitle[1].trim();
                    }

                    let taskInstructions = rawCleanBody;

                    let attachedFileName = '';
                    const attMatch = (m.body || '').match(/📎 Attached:\s*([^<]+)/i);
                    if (attMatch && attMatch[1]) {
                        attachedFileName = attMatch[1].trim();
                    }

                    // Convert UTC timestamp from Odoo database to user's local browser timezone
                    let localFormattedDate = '';
                    if (m.date) {
                        try {
                            const utcDate = new Date(m.date.replace(' ', 'T') + 'Z');
                            if (!isNaN(utcDate.getTime())) {
                                const yyyy = utcDate.getFullYear();
                                const mm = String(utcDate.getMonth() + 1).padStart(2, '0');
                                const dd = String(utcDate.getDate()).padStart(2, '0');
                                const hh = String(utcDate.getHours()).padStart(2, '0');
                                const min = String(utcDate.getMinutes()).padStart(2, '0');
                                localFormattedDate = `${yyyy}-${mm}-${dd} ${hh}:${min}`;
                            } else {
                                localFormattedDate = m.date.substring(0, 16);
                            }
                        } catch (err) {
                            localFormattedDate = m.date.substring(0, 16);
                        }
                    }

                    let icon = 'fa fa-tasks';
                    let modalTitle = m.subject || 'Task Details';
                    let topLabel = 'TASK TITLE';
                    let leftLabel = 'ASSIGNED BY';
                    let rightLabel = 'ASSIGNED DATE';
                    let bottomLabel = 'WORK INSTRUCTIONS';
                    let actionBtnLabel = 'Open Task';

                    if (m.model === 'service.ticket.voucher.batch') {
                        icon = 'fa fa-file-text-o';
                        actionBtnLabel = 'View Voucher';
                        topLabel = 'VOUCHER ID';

                        // Extract clean Voucher ID (e.g. VCH/TCK-0011/...)
                        const vchMatch = (m.record_name || m.subject || rawCleanBody).match(/(VCH\/[^\s,]+)/i);
                        if (vchMatch && vchMatch[1]) {
                            taskTitle = vchMatch[1].trim();
                        } else {
                            taskTitle = taskTitle.replace(/^(Voucher Approval|Voucher Approved|Voucher Rejected):\s*/i, '').trim();
                        }

                        const isRejected = (m.subject || rawCleanBody).toLowerCase().includes('rejected');
                        const isApproved = (m.subject || rawCleanBody).toLowerCase().includes('approved');

                        if (isRejected) {
                            icon = 'fa fa-times-circle text-danger';
                            modalTitle = 'Voucher Rejected';
                            leftLabel = 'REVIEWED BY';
                            rightLabel = 'STATUS & DATE';
                            bottomLabel = 'REJECTION REASON';

                            // Extract the actual rejection reason cleanly
                            const reasonMatch = rawCleanBody.match(/Reason:\s*(.*)$/i);
                            if (reasonMatch && reasonMatch[1]) {
                                taskInstructions = reasonMatch[1].trim();
                            } else {
                                taskInstructions = rawCleanBody;
                            }
                        } else if (isApproved) {
                            icon = 'fa fa-check-circle text-success';
                            modalTitle = 'Voucher Approved';
                            leftLabel = 'APPROVED BY';
                            rightLabel = 'STATUS & DATE';
                            bottomLabel = 'APPROVAL REMARKS';

                            const amtMatch = rawCleanBody.match(/Approved Amount:\s*(₹?\s*[\d,.]+)/i);
                            taskInstructions = amtMatch ? `All expenses approved (${amtMatch[1].trim()}).` : 'All expenses approved for payment.';
                        } else {
                            modalTitle = 'Voucher Approval Request';
                            leftLabel = 'SUBMITTED BY';
                            rightLabel = 'AMOUNT & DATE';
                            bottomLabel = 'EXPENSE DETAILS';

                            // Clean instructions for approval request
                            const subMatch = rawCleanBody.match(/Ticket:\s*(.*)$/i);
                            if (subMatch && subMatch[1]) {
                                taskInstructions = `Ticket: ${subMatch[1].trim()}`;
                            }
                        }
                    } else if (m.model === 'service.ticket') {
                        icon = 'fa fa-wrench';
                        modalTitle = 'Service Ticket Assigned';
                        topLabel = 'TICKET TITLE & COMPLAINT';
                        leftLabel = 'CUSTOMER & SITE';
                        rightLabel = 'PRIORITY & SCHEDULE';
                        bottomLabel = 'PROBLEM DESCRIPTION';
                        actionBtnLabel = 'Open Ticket';

                        taskTitle = taskTitle.replace(/^Ticket Assigned:\s*/i, '').trim();
                        const probMatch = rawCleanBody.match(/Problem:\s*(.*)$/i);
                        if (probMatch && probMatch[1]) {
                            taskInstructions = probMatch[1].trim();
                        }
                    } else if (m.model === 'crm.lead') {
                        icon = 'fa fa-briefcase';
                        modalTitle = 'Lead Assigned';
                        topLabel = 'LEAD TITLE';
                        leftLabel = 'ASSIGNED BY';
                        rightLabel = 'CONTACT & DATE';
                        bottomLabel = 'INQUIRY DETAILS';
                        actionBtnLabel = 'Open Lead';

                        taskTitle = taskTitle.replace(/^Lead Assigned:\s*/i, '').trim();
                        const detMatch = rawCleanBody.match(/Details:\s*(.*)$/i);
                        if (detMatch && detMatch[1]) {
                            taskInstructions = detMatch[1].trim();
                        }
                    } else {
                        // Task
                        taskTitle = taskTitle.replace(/^New Task:\s*/i, '').trim();
                        const instMatch = rawCleanBody.match(/Instructions:\s*(.*)$/i);
                        if (instMatch && instMatch[1]) {
                            taskInstructions = instMatch[1].trim();
                        }
                    }

                    return {
                        id: m.id,
                        res_id: m.res_id,
                        model: m.model,
                        sender: senderName || 'Administrator',
                        task_title: taskTitle,
                        task_note: taskInstructions,
                        attachment_name: attachedFileName,
                        attachment_ids: m.attachment_ids || [],
                        date: localFormattedDate,
                        icon: icon,
                        modalTitle: modalTitle,
                        topLabel: topLabel,
                        leftLabel: leftLabel,
                        rightLabel: rightLabel,
                        bottomLabel: bottomLabel,
                        actionBtnLabel: actionBtnLabel
                    };
                });
                this.state.notifications = [...crmCards, ...mailCards].slice(0, 15);
            } catch (e) {
                console.error("Notifications fetch error:", e);
                this.state.notifications = [];
            }
        }
    }

    async dismissNotification(notifId, ev) {
        if (ev) ev.stopPropagation();
        const dismissedIds = JSON.parse(localStorage.getItem('crm_dismissed_notifs') || '[]');
        if (!dismissedIds.includes(notifId)) {
            dismissedIds.push(notifId);
            localStorage.setItem('crm_dismissed_notifs', JSON.stringify(dismissedIds));
        }
        this.state.notifications = this.state.notifications.filter(n => n.id !== notifId);
        this.loadNotifCount();

        // Also remove notification from database for current user
        try {
            if (String(notifId).startsWith('crm_')) {
                const cId = parseInt(String(notifId).replace('crm_', ''), 10);
                await rpc('/web/dataset/call_kw', {
                    model: 'crm.notification',
                    method: 'write',
                    args: [[cId], { state: 'read' }],
                    kwargs: {}
                });
            } else {
                const partnerId = await this._getCurrentPartnerId();
                if (partnerId && notifId) {
                    await rpc('/web/dataset/call_kw', {
                        model: 'mail.message',
                        method: 'write',
                        args: [[notifId], {
                            partner_ids: [[3, partnerId]]
                        }],
                        kwargs: {}
                    });
                }
            }
        } catch (e) {
            // Ignore
        }
    }

    async clearAllNotifications(ev) {
        if (ev) ev.stopPropagation();
        const dismissedIds = JSON.parse(localStorage.getItem('crm_dismissed_notifs') || '[]');
        const idsToRemove = this.state.notifications.map(n => n.id);
        this.state.notifications.forEach(n => {
            if (!dismissedIds.includes(n.id)) {
                dismissedIds.push(n.id);
            }
        });
        localStorage.setItem('crm_dismissed_notifs', JSON.stringify(dismissedIds));
        this.state.notifications = [];
        this.state.notifCount = 0;

        // Permanently unbind partner from all cleared messages in database
        try {
            const uid = this.state.viewAsUserId || user.userId;
            if (uid) {
                await rpc('/web/dataset/call_kw', {
                    model: 'crm.notification',
                    method: 'action_mark_all_read',
                    args: [],
                    kwargs: {}
                });
            }
            const partnerId = await this._getCurrentPartnerId();
            if (partnerId && idsToRemove.length > 0) {
                for (const mid of idsToRemove) {
                    if (String(mid).startsWith('crm_')) continue;
                    await rpc('/web/dataset/call_kw', {
                        model: 'mail.message',
                        method: 'write',
                        args: [[mid], {
                            partner_ids: [[3, partnerId]]
                        }],
                        kwargs: {}
                    });
                }
            }
        } catch (e) {
            // Ignore
        }
    }

    openNotificationMaster(ev) {
        if (ev) ev.stopPropagation();
        this.state.notifOpen = false;
        this.actionService.doAction("custom_crm_extended.action_crm_notification");
    }

    openTaskManagement(ev) {
        if (ev) ev.stopPropagation();
        this.state.notifOpen = false;
        this.actionService.doAction("custom_crm_extended.action_crm_task_management");
    }

    openPersonalTodo(ev) {
        if (ev) ev.stopPropagation();
        this.state.notifOpen = false;
        this.actionService.doAction("custom_crm_extended.action_crm_personal_todo");
    }

    openLead(notif) {
        this.state.notifOpen = false;
        this.openTaskDetailModal(notif);
    }

    openRecord(notif) {
        this.closeTaskDetailModal();
        if (notif && notif.model && notif.res_id) {
            this.actionService.doAction({
                type: 'ir.actions.act_window',
                res_model: notif.model,
                res_id: notif.res_id,
                view_mode: 'form',
                views: [[false, 'form']],
                target: 'current'
            });
        }
    }

    openTaskDetailModal(notif) {
        this.state.selectedTaskDetail = notif;
        this.state.taskDetailModalOpen = true;
    }

    closeTaskDetailModal() {
        this.state.taskDetailModalOpen = false;
        this.state.selectedTaskDetail = null;
    }

    get salesTrendMonths() {
        let months = [];
        if (this.state.salesRangeMonths === 'custom' && this.state.customChartData) {
            months = this.state.customChartData;
        } else if (this.state.realSalesMonths && this.state.realSalesMonths.length > 0) {
            months = this.state.realSalesMonths;
        }

        if (!months.length) {
            return [];
        }

        const maxVal = Math.max(...months.map(m => m.total), 1);
        return months.map(m => {
            const heightPct = m.total > 0 ? Math.min(95, Math.max(12, Math.round((m.total / maxVal) * 90))) : 8;
            return {
                ...m,
                heightPct,
                currentHeightPct: m.currentHeightPct || heightPct,
                isHovered: Boolean(m.isHovered),
            };
        });
    }

    get totalComplaints() {
        return (this.state.complaintBreakdown || 0) +
            (this.state.complaintPm || 0) +
            (this.state.complaintFreeCall || 0) +
            (this.state.complaintInstallation || 0);
    }

    get complaintBreakdownPct() {
        const total = this.totalComplaints;
        if (!total) return 0;
        return Math.round(((this.state.complaintBreakdown || 0) / total) * 100);
    }

    get complaintPmPct() {
        const total = this.totalComplaints;
        if (!total) return 0;
        return Math.round(((this.state.complaintPm || 0) / total) * 100);
    }

    get complaintFreeCallPct() {
        const total = this.totalComplaints;
        if (!total) return 0;
        return Math.round(((this.state.complaintFreeCall || 0) / total) * 100);
    }

    get complaintInstallationPct() {
        const total = this.totalComplaints;
        if (!total) return 0;
        return Math.round(((this.state.complaintInstallation || 0) / total) * 100);
    }



    openCustomDateModal() {
        this.state.customDateError = "";
        this.state.customDateModalOpen = true;
    }

    closeCustomDateModal() {
        this.state.customDateError = "";
        this.state.customDateModalOpen = false;
    }

    onDateInputKeydown(e, fieldName) {
        if (e.key === " " || e.key === "Spacebar") {
            e.preventDefault();
            let val = (this.state[fieldName] || "").trim();
            const parts = val.split("/");
            if (parts.length === 1 && parts[0].length >= 1 && parts[0].length <= 2) {
                // Autopad day with 0 if needed
                const day = parts[0].padStart(2, "0");
                this.state[fieldName] = day + "/";
            } else if (parts.length === 2 && parts[1].length >= 1 && parts[1].length <= 2) {
                // Autopad month with 0 if needed
                const month = parts[1].padStart(2, "0");
                this.state[fieldName] = parts[0] + "/" + month + "/";
            }
            return;
        }

        if (e.key === "Enter") {
            e.preventDefault();
            this.applyCustomDateRange();
            return;
        }

        // Allow navigation, control keys, Tab, Backspace, Delete
        if (e.ctrlKey || e.metaKey || e.altKey || [
            "Backspace", "Delete", "Tab", "ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "Home", "End"
        ].includes(e.key)) {
            return;
        }

        // If user types '/' but 2 slashes already exist, or typing consecutive slashes
        if (e.key === "/") {
            const val = this.state[fieldName] || "";
            const slashCount = (val.match(/\//g) || []).length;
            if (slashCount >= 2 || val.endsWith("/") || val.length === 0) {
                e.preventDefault();
                this.showToast("Cannot add extra '/'");
                return;
            }
        }

        // If typing a single character that is NOT a number and NOT slash, show warning toast
        if (e.key.length === 1 && !/[0-9/]/.test(e.key)) {
            e.preventDefault();
            this.showToast("Only numbers and '/' are allowed");
        }
    }

    onDateInputChange(e, fieldName) {
        let val = e.target.value.replace(/[^0-9/]/g, "");
        // Only auto-add slash when typing forward if exactly 2 digits (day) or 5 chars (day/month)
        const current = this.state[fieldName] || "";
        if (val.length > current.length) {
            if (val.length === 2 && !val.includes("/")) {
                val = val + "/";
            } else if (val.length === 5 && (val.match(/\//g) || []).length === 1) {
                val = val + "/";
            }
        }
        if (val.length > 10) {
            val = val.substring(0, 10);
        }
        e.target.value = val;
        this.state[fieldName] = val;
    }

    validateDateInput(rawStr, fieldLabel) {
        if (!rawStr || !rawStr.trim()) {
            return { error: `Please enter ${fieldLabel}` };
        }
        const parts = rawStr.trim().split("/");
        if (parts.length !== 3) {
            return { error: `${fieldLabel} must be in DD/MM/YYYY format` };
        }
        let [dStr, mStr, yStr] = parts.map(p => p.trim());
        if (!dStr || !mStr || !yStr) {
            return { error: `Please complete ${fieldLabel} in DD/MM/YYYY format` };
        }

        // Smart year parsing (2 digits -> 4 digits)
        if (yStr.length === 2) {
            const currentYearPrefix = String(new Date().getFullYear()).substring(0, 2);
            yStr = currentYearPrefix + yStr;
        } else if (yStr.length === 4 && yStr.startsWith("0")) {
            yStr = yStr.replace(/^0+/, "");
            if (yStr.length === 2) {
                const currentYearPrefix = String(new Date().getFullYear()).substring(0, 2);
                yStr = currentYearPrefix + yStr;
            }
        }
        if (yStr.length !== 4) {
            return { error: `Please enter a 4-digit year for ${fieldLabel}` };
        }

        const day = parseInt(dStr, 10);
        const month = parseInt(mStr, 10);
        const year = parseInt(yStr, 10);

        if (isNaN(day) || isNaN(month) || isNaN(year)) {
            return { error: `Please enter valid numbers for ${fieldLabel}` };
        }

        // Check month bounds
        if (month < 1 || month > 12) {
            return { error: `Invalid month in ${fieldLabel}! Month must be between 01 and 12` };
        }

        // Check day bounds for specific month & leap year
        const maxDaysInMonth = new Date(year, month, 0).getDate();
        if (day < 1 || day > maxDaysInMonth) {
            return { error: `Invalid day in ${fieldLabel}! Maximum day for this month is ${maxDaysInMonth}` };
        }

        const padD = String(day).padStart(2, "0");
        const padM = String(month).padStart(2, "0");
        const dateStr = `${year}-${padM}-${padD}`;
        const dateObj = new Date(year, month - 1, day, 23, 59, 59);

        // Check future date
        const today = new Date();
        today.setHours(23, 59, 59, 999);
        if (dateObj > today) {
            return { error: `${fieldLabel} cannot be in the future` };
        }

        return { dateStr: dateStr, dateObj: dateObj };
    }

    async applyCustomDateRange() {
        const startCheck = this.validateDateInput(this.state.customStartDateInput, "Start Date");
        if (startCheck.error) {
            this.state.customDateError = startCheck.error;
            this.showToast(startCheck.error);
            return;
        }

        const endCheck = this.validateDateInput(this.state.customEndDateInput, "End Date");
        if (endCheck.error) {
            this.state.customDateError = endCheck.error;
            this.showToast(endCheck.error);
            return;
        }

        const startStr = startCheck.dateStr;
        const endStr = endCheck.dateStr;

        if (startStr > endStr) {
            this.state.customDateError = "Start date cannot be after End date";
            this.showToast("Start date cannot be after End date");
            return;
        }

        this.state.customDateError = "";
        this.closeCustomDateModal();
        this.state.salesRangeMonths = 'custom';

        const d1 = startCheck.dateObj;
        const d2 = endCheck.dateObj;
        const diffDays = Math.ceil(Math.abs(d2 - d1) / (1000 * 60 * 60 * 24));

        try {
            if (diffDays <= 1) {
                // 1 Day -> 4 Time slots (Hours)
                this.state.customRangeType = "hour";
                await this._fetchHourlySales(startStr);
            } else if (diffDays <= 7) {
                // Up to 1 Week (<= 7 days) -> 7 Daily Bars
                this.state.customRangeType = "day";
                await this._fetchDailySales(startStr, endStr);
            } else if (diffDays <= 60) {
                // Between 1 week and 2 months (e.g., 4 or 5 weeks) -> Weekly Bars
                this.state.customRangeType = "week";
                await this._fetchWeeklySales(startStr, endStr);
            } else {
                // Multi-Month (> 60 days) -> Monthly Bars
                this.state.customRangeType = "month";
                await this._fetchMonthlySales(startStr, endStr);
            }
        } catch (err) {
            console.error("Custom date range query error:", err);
            this.state.customChartData = [];
        }
    }

    _getSalesChartUserDomain() {
        if (this.state.viewAsUserId && this.state.viewAsScopes?.lead !== 'all' && this.state.viewAsScopes?.lead !== 'admin') {
            const allowed = (this.state.viewAsLeadUids && this.state.viewAsLeadUids.length)
                ? this.state.viewAsLeadUids
                : [this.state.viewAsUserId];
            return [["user_id", "in", allowed]];
        }
        return [];
    }

    async _fetchHourlySales(dateStr) {
        const domain = [
            ["date_order", ">=", dateStr + " 00:00:00"],
            ["date_order", "<=", dateStr + " 23:59:59"],
            "|",
            ["x_quote_stage", "=", "won"],
            ["state", "in", ["sale", "done"]],
            ...this._getSalesChartUserDomain()
        ];
        if (this.state.selectedCompanies && this.state.selectedCompanies.length) {
            domain.push(["company_id", "in", this.state.selectedCompanies]);
        }
        const orders = await rpc("/web/dataset/call_kw", {
            model: "sale.order", method: "search_read",
            args: [domain], kwargs: { fields: ["date_order", "amount_total", "amount_untaxed"] }
        });
        // Blocks covering business and full operating day
        const blocks = [
            { label: "Morning (9am-12pm)", shortLabel: "9am-12pm", startH: 0, endH: 12, total: 0, startDt: `${dateStr} 00:00:00`, endDt: `${dateStr} 12:00:00`, days: 1 },
            { label: "Afternoon (12pm-3pm)", shortLabel: "12pm-3pm", startH: 12, endH: 15, total: 0, startDt: `${dateStr} 12:00:01`, endDt: `${dateStr} 15:00:00`, days: 1 },
            { label: "Late Afternoon (3pm-6pm)", shortLabel: "3pm-6pm", startH: 15, endH: 18, total: 0, startDt: `${dateStr} 15:00:01`, endDt: `${dateStr} 18:00:00`, days: 1 },
            { label: "Evening (6pm-9pm+)", shortLabel: "6pm-9pm", startH: 18, endH: 24, total: 0, startDt: `${dateStr} 18:00:01`, endDt: `${dateStr} 23:59:59`, days: 1 },
        ];
        orders.forEach(o => {
            if (!o.date_order) return;
            // Parse Odoo UTC datetime string "YYYY-MM-DD HH:MM:SS" into local Date
            const isoStr = o.date_order.includes("T") ? o.date_order : o.date_order.replace(" ", "T") + "Z";
            const orderDate = new Date(isoStr);
            const h = orderDate.getHours();
            const blk = blocks.find(b => h >= b.startH && h < b.endH);
            if (blk) {
                blk.total += (o.amount_total || o.amount_untaxed || 0);
            } else if (blocks.length > 0) {
                // If before 9am, attribute to morning block; if after 9pm, evening block
                if (h < 12) blocks[0].total += (o.amount_total || o.amount_untaxed || 0);
                else blocks[blocks.length - 1].total += (o.amount_total || o.amount_untaxed || 0);
            }
        });
        this.state.customChartData = blocks.map(b => ({
            ...b,
            label: b.shortLabel,
            tooltipLabel: b.label
        }));
    }

    async _fetchDailySales(startStr, endStr) {
        const domain = [
            ["date_order", ">=", startStr + " 00:00:00"],
            ["date_order", "<=", endStr + " 23:59:59"],
            "|",
            ["x_quote_stage", "=", "won"],
            ["state", "in", ["sale", "done"]],
            ...this._getSalesChartUserDomain()
        ];
        if (this.state.selectedCompanies && this.state.selectedCompanies.length) {
            domain.push(["company_id", "in", this.state.selectedCompanies]);
        }
        const orders = await rpc("/web/dataset/call_kw", {
            model: "sale.order", method: "search_read",
            args: [domain], kwargs: { fields: ["date_order", "amount_total", "amount_untaxed"] }
        });
        const dayMap = {};
        const dCurrent = new Date(startStr);
        const dEnd = new Date(endStr);
        const dayNames = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
        while (dCurrent <= dEnd) {
            const k = `${dCurrent.getFullYear()}-${String(dCurrent.getMonth() + 1).padStart(2, "0")}-${String(dCurrent.getDate()).padStart(2, "0")}`;
            dayMap[k] = 0;
            dCurrent.setDate(dCurrent.getDate() + 1);
        }

        orders.forEach(o => {
            if (!o.date_order) return;
            const dayKey = o.date_order.substring(0, 10);
            if (dayMap[dayKey] !== undefined) {
                dayMap[dayKey] += (o.amount_total || o.amount_untaxed || 0);
            }
        });
        const dayKeys = Object.keys(dayMap).sort();
        this.state.customChartData = dayKeys.map(k => {
            const parts = k.split("-"); // [YYYY, MM, DD]
            const dObj = new Date(k);
            const wDay = dayNames[dObj.getDay()];
            const indianDate = `${parts[2]}-${parts[1]}`;
            return {
                label: `${wDay} ${parts[2]}`, // e.g. Mon 01
                tooltipLabel: `${wDay}, ${indianDate}`,
                total: dayMap[k],
                fullDay: k,
                days: 1
            };
        });
    }

    async _fetchWeeklySales(startStr, endStr) {
        const domain = [
            ["date_order", ">=", startStr + " 00:00:00"],
            ["date_order", "<=", endStr + " 23:59:59"],
            "|",
            ["x_quote_stage", "=", "won"],
            ["state", "in", ["sale", "done"]],
            ...this._getSalesChartUserDomain()
        ];
        if (this.state.selectedCompanies && this.state.selectedCompanies.length) {
            domain.push(["company_id", "in", this.state.selectedCompanies]);
        }
        const orders = await rpc("/web/dataset/call_kw", {
            model: "sale.order", method: "search_read",
            args: [domain], kwargs: { fields: ["date_order", "amount_total", "amount_untaxed"] }
        });

        const weeks = [];
        const dCurrent = new Date(startStr);
        const dEnd = new Date(endStr);
        let weekIdx = 1;

        while (dCurrent <= dEnd) {
            const wStart = new Date(dCurrent);
            const wEnd = new Date(dCurrent);
            wEnd.setDate(wEnd.getDate() + 6);
            if (wEnd > dEnd) {
                wEnd.setTime(dEnd.getTime());
            }

            const wStartStr = `${wStart.getFullYear()}-${String(wStart.getMonth() + 1).padStart(2, "0")}-${String(wStart.getDate()).padStart(2, "0")}`;
            const wEndStr = `${wEnd.getFullYear()}-${String(wEnd.getMonth() + 1).padStart(2, "0")}-${String(wEnd.getDate()).padStart(2, "0")}`;
            const daysCount = Math.round((wEnd - wStart) / (1000 * 60 * 60 * 24)) + 1;

            const startDay = String(wStart.getDate()).padStart(2, "0");
            const startMonth = String(wStart.getMonth() + 1).padStart(2, "0");
            const endDay = String(wEnd.getDate()).padStart(2, "0");
            const endMonth = String(wEnd.getMonth() + 1).padStart(2, "0");
            const weekRangeLabel = `W${weekIdx}(${wStart.getDate()}-${wEnd.getDate()})`;

            // Initialize daily breakdown for this week
            const dayTotals = {};
            const curDay = new Date(wStart);
            while (curDay <= wEnd) {
                const dayKey = `${curDay.getFullYear()}-${String(curDay.getMonth() + 1).padStart(2, "0")}-${String(curDay.getDate()).padStart(2, "0")}`;
                dayTotals[dayKey] = 0;
                curDay.setDate(curDay.getDate() + 1);
            }

            weeks.push({
                label: weekRangeLabel,
                shortLabel: weekRangeLabel,
                tooltipLabel: `Week ${weekIdx} (${startDay}-${startMonth} to ${endDay}-${endMonth})`,
                startDt: `${wStartStr} 00:00:00`,
                endDt: `${wEndStr} 23:59:59`,
                total: 0,
                days: daysCount,
                dayTotals: dayTotals,
                wStart: wStart,
                wEnd: wEnd
            });

            dCurrent.setDate(dCurrent.getDate() + 7);
            weekIdx++;
        }

        orders.forEach(o => {
            if (!o.date_order) return;
            const oDate = o.date_order;
            const dayKey = oDate.substring(0, 10);
            const w = weeks.find(item => oDate >= item.startDt && oDate <= item.endDt);
            if (w) {
                const amt = (o.amount_total || o.amount_untaxed || 0);
                w.total += amt;
                if (w.dayTotals && w.dayTotals[dayKey] !== undefined) {
                    w.dayTotals[dayKey] += amt;
                }
            }
        });

        this.state.customChartData = weeks;
    }

    async _fetchMonthlySales(startStr, endStr) {
        const domain = [
            ["date_order", ">=", startStr + " 00:00:00"],
            ["date_order", "<=", endStr + " 23:59:59"],
            "|",
            ["x_quote_stage", "=", "won"],
            ["state", "in", ["sale", "done"]],
            ...this._getSalesChartUserDomain()
        ];
        if (this.state.selectedCompanies && this.state.selectedCompanies.length) {
            domain.push(["company_id", "in", this.state.selectedCompanies]);
        }
        const orders = await rpc("/web/dataset/call_kw", {
            model: "sale.order", method: "search_read",
            args: [domain], kwargs: { fields: ["date_order", "amount_total", "amount_untaxed"] }
        });
        const monthNames = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

        const [startY, startM, startD] = startStr.split("-").map(Number);
        const [endY, endM, endD] = endStr.split("-").map(Number);

        // Calculate total months count between start and end
        const totalMonths = ((endY - startY) * 12) + (endM - startM) + 1;

        // Grouping rule:
        // - Up to 12 months (like 1Y, FY, or any 1-year custom range): Show ALL 12 monthly bars (Jan, Feb...)
        // - If > 12 months: Group dynamically into max 8 to 10 bars so card width never stretches
        let stepMonths = 1;
        if (totalMonths > 12) {
            const TARGET_MAX_BARS = 8;
            stepMonths = Math.max(2, Math.ceil(totalMonths / TARGET_MAX_BARS));
            if (stepMonths > 2 && stepMonths <= 4) stepMonths = 3; // Quarterly
            else if (stepMonths > 4 && stepMonths <= 8) stepMonths = 6; // Half-Yearly
            else if (stepMonths > 8) stepMonths = 12; // Yearly
        }

        const buckets = [];
        let cur = new Date(startY, startM - 1, 1);
        const stopDate = new Date(endY, endM - 1, 1);

        while (cur <= stopDate) {
            const bStart = new Date(cur.getFullYear(), cur.getMonth(), 1);
            const bEndMonth = new Date(cur.getFullYear(), cur.getMonth() + stepMonths, 0); // last day of bucket
            const bEnd = bEndMonth > new Date(endY, endM - 1, endD) ? new Date(endY, endM - 1, endD) : bEndMonth;

            const bStartYr = bStart.getFullYear();
            const bStartMo = bStart.getMonth();
            const bEndYr = bEnd.getFullYear();
            const bEndMo = bEnd.getMonth();

            const startYrShort = `'${String(bStartYr).slice(-2)}`;
            const endYrShort = `'${String(bEndYr).slice(-2)}`;

            let label = "";
            let subLabel = "";
            let tooltipLabel = "";

            if (stepMonths === 1) {
                // 1 Month: e.g. Jan '25 or Jan with year in subLabel
                label = monthNames[bStartMo];
                subLabel = startYrShort;
                tooltipLabel = `${monthNames[bStartMo]} ${bStartYr}`;
            } else if (stepMonths === 3 && (bStartMo % 3 === 0)) {
                // Quarter: Q1 '24, Q2 '24, Q1 '25...
                const qNum = Math.floor(bStartMo / 3) + 1;
                label = `Q${qNum}`;
                subLabel = startYrShort;
                tooltipLabel = `Q${qNum} ${bStartYr} (${monthNames[bStartMo]} - ${monthNames[bEndMo]})`;
            } else if (stepMonths >= 12) {
                // Full Year: 2024, 2025...
                label = `${bStartYr}`;
                subLabel = "";
                tooltipLabel = `Year ${bStartYr}`;
            } else {
                // Multi-month: e.g. Jan-Jun with '24 or '25 below it!
                label = `${monthNames[bStartMo]}-${monthNames[bEndMo]}`;
                subLabel = bStartYr === bEndYr ? startYrShort : `${startYrShort}-${endYrShort}`;
                tooltipLabel = `${monthNames[bStartMo]} ${bStartYr} - ${monthNames[bEndMo]} ${bEndYr}`;
            }

            const startDtStr = `${bStartYr}-${String(bStartMo + 1).padStart(2, "0")}-${String(bStart.getDate()).padStart(2, "0")} 00:00:00`;
            const endDtStr = `${bEndYr}-${String(bEndMo + 1).padStart(2, "0")}-${String(bEnd.getDate()).padStart(2, "0")} 23:59:59`;
            const daysInBucket = Math.round((bEnd - bStart) / (1000 * 60 * 60 * 24)) + 1;

            buckets.push({
                label: label,
                subLabel: subLabel,
                tooltipLabel: tooltipLabel,
                startDt: startDtStr,
                endDt: endDtStr,
                total: 0,
                days: daysInBucket,
                fullMonth: stepMonths === 1 ? `${bStartYr}-${String(bStartMo + 1).padStart(2, "0")}` : null
            });

            cur.setMonth(cur.getMonth() + stepMonths);
        }

        // Sum orders into matching buckets
        orders.forEach(o => {
            if (!o.date_order) return;
            const oDate = o.date_order;
            const b = buckets.find(item => oDate >= item.startDt && oDate <= item.endDt);
            if (b) {
                b.total += (o.amount_total || o.amount_untaxed || 0);
            }
        });

        this.state.customChartData = buckets;
    }

    get currentFiscalYearStart() {
        const now = new Date();
        const currentYear = now.getFullYear();
        return now.getMonth() >= 3 ? currentYear : currentYear - 1;
    }

    get canStepForward() {
        if (this.state.salesRangeMonths === 'fy') {
            if (!this.state.salesFiscalYear) return false;
            const parts = this.state.salesFiscalYear.split("-");
            const sy = parseInt(parts[0], 10);
            return sy < this.currentFiscalYearStart;
        }
        return (this.state.salesRangeOffset || 0) > 0;
    }

    get fiscalYearOptions() {
        const baseYear = this.currentFiscalYearStart;

        const list = [
            { code: `${baseYear}-${String(baseYear + 1).slice(-2)}`, label: `FY ${baseYear}-${String(baseYear + 1).slice(-2)}`, startYear: baseYear },
            { code: `${baseYear - 1}-${String(baseYear).slice(-2)}`, label: `FY ${baseYear - 1}-${String(baseYear).slice(-2)}`, startYear: baseYear - 1 },
            { code: `${baseYear - 2}-${String(baseYear - 1).slice(-2)}`, label: `FY ${baseYear - 2}-${String(baseYear - 1).slice(-2)}`, startYear: baseYear - 2 },
        ];

        // If user stepped back further into older FY with arrows, add that FY to the options so it shows in the dropdown
        if (this.state.salesFiscalYear && !list.some(f => f.code === this.state.salesFiscalYear)) {
            const parts = this.state.salesFiscalYear.split("-");
            const sy = parseInt(parts[0], 10);
            if (!isNaN(sy)) {
                list.push({
                    code: this.state.salesFiscalYear,
                    label: `FY ${this.state.salesFiscalYear}`,
                    startYear: sy
                });
            }
        }
        return list;
    }

    async loadSalesTrendRange(monthsCount = 6, offset = 0) {
        try {
            const now = new Date();
            let start, end, targetMonths = [];
            const monthNames = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

            if (this.state.salesFiscalYear) {
                // Fiscal Year mode: 12 months from April (startYear) to March (startYear + 1)
                // When navigating back with <, offset increases (1, 2...), so subtract offset to go back in time!
                const fy = this.fiscalYearOptions.find(f => f.code === this.state.salesFiscalYear) || this.fiscalYearOptions[0];
                const startYear = fy.startYear - offset;
                start = new Date(startYear, 3, 1); // 1st April
                end = new Date(startYear + 1, 2, 31, 23, 59, 59); // 31st March

                for (let m = 3; m <= 14; m++) {
                    const d = new Date(startYear, m, 1);
                    targetMonths.push({
                        date: d,
                        key: `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`
                    });
                }
            } else {
                // Relative months with infinite offset
                // offset = 0 is current, offset = 1 is 1 period back, offset = 2 is 2 periods back...
                const endMonthOffset = offset * monthsCount;
                const startMonthOffset = endMonthOffset + (monthsCount - 1);
                start = new Date(now.getFullYear(), now.getMonth() - startMonthOffset, 1);
                const endDateRef = new Date(now.getFullYear(), now.getMonth() - endMonthOffset, 1);
                end = new Date(endDateRef.getFullYear(), endDateRef.getMonth() + 1, 0, 23, 59, 59);

                for (let i = monthsCount - 1; i >= 0; i--) {
                    const d = new Date(now.getFullYear(), now.getMonth() - endMonthOffset - i, 1);
                    targetMonths.push({
                        date: d,
                        key: `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`
                    });
                }
            }

            const startStr = `${start.getFullYear()}-${String(start.getMonth() + 1).padStart(2, "0")}-01`;
            const endStr = `${end.getFullYear()}-${String(end.getMonth() + 1).padStart(2, "0")}-${String(end.getDate()).padStart(2, "0")}`;

            const domain = [
                ["date_order", ">=", startStr + " 00:00:00"],
                ["date_order", "<=", endStr + " 23:59:59"],
                "|",
                ["x_quote_stage", "=", "won"],
                ["state", "in", ["sale", "done"]],
                ...this._getSalesChartUserDomain()
            ];
            if (this.state.selectedCompanies && this.state.selectedCompanies.length) {
                domain.push(["company_id", "in", this.state.selectedCompanies]);
            }
            const orders = await rpc("/web/dataset/call_kw", {
                model: "sale.order", method: "search_read",
                args: [domain], kwargs: { fields: ["date_order", "amount_total", "amount_untaxed"] }
            });

            const monthMap = {};
            targetMonths.forEach(tm => {
                monthMap[tm.key] = 0;
            });

            orders.forEach(o => {
                if (!o.date_order) return;
                const mKey = o.date_order.substring(0, 7);
                if (monthMap[mKey] !== undefined) {
                    monthMap[mKey] += (o.amount_total || o.amount_untaxed || 0);
                }
            });

            this.state.realSalesMonths = targetMonths.map(tm => {
                const parts = tm.key.split("-");
                const mIndex = parseInt(parts[1], 10) - 1;
                const daysInMonth = new Date(Number(parts[0]), mIndex + 1, 0).getDate();
                const yrShort = parts[0].slice(-2);
                return {
                    label: targetMonths.length > 6 ? monthNames[mIndex] : `${monthNames[mIndex]} '${yrShort}`,
                    fullLabel: `${monthNames[mIndex]} ${parts[0]}`,
                    total: monthMap[tm.key] || 0,
                    fullMonth: tm.key,
                    days: daysInMonth
                };
            });
        } catch (err) {
            console.error("Error loading sales trend range:", err);
            this.state.realSalesMonths = [];
        }
    }

    setSalesRange(range) {
        if (range === 'custom') {
            this.openCustomDateModal();
            return;
        }
        this.state.salesRangeMonths = range;
        this.state.salesFiscalYear = null;
        this.state.salesRangeOffset = 0;
        this.state.scrubTooltip.visible = false;
        this.loadSalesTrendRange(range, 0);
    }

    toggleFyDropdown() {
        this.state.fyDropdownOpen = !this.state.fyDropdownOpen;
    }

    setFiscalYear(fyCode) {
        if (!fyCode) return;
        this.state.salesFiscalYear = fyCode;
        this.state.salesRangeMonths = 'fy';
        this.state.salesRangeOffset = 0;
        this.state.fyDropdownOpen = false;
        this.state.scrubTooltip.visible = false;
        this.loadSalesTrendRange(12, 0);
    }

    salesRangePrev() {
        if (this.state.salesRangeMonths === 'fy') {
            const fy = this.fiscalYearOptions.find(f => f.code === this.state.salesFiscalYear) || this.fiscalYearOptions[0];
            const prevYear = fy.startYear - 1;
            const newCode = `${prevYear}-${String(prevYear + 1).slice(-2)}`;
            this.state.salesFiscalYear = newCode;
            this.state.salesRangeOffset = 0;
            this.state.scrubTooltip.visible = false;
            this.loadSalesTrendRange(12, 0);
        } else {
            this.state.salesRangeOffset = (this.state.salesRangeOffset || 0) + 1;
            this.state.scrubTooltip.visible = false;
            this.loadSalesTrendRange(this.state.salesRangeMonths, this.state.salesRangeOffset);
        }
    }

    salesRangeNext() {
        if (this.state.salesRangeMonths === 'fy') {
            const fy = this.fiscalYearOptions.find(f => f.code === this.state.salesFiscalYear) || this.fiscalYearOptions[0];
            const maxFY = this.fiscalYearOptions[0];
            if (fy.startYear >= maxFY.startYear) return; // Cannot go into future FY
            const nextYear = fy.startYear + 1;
            const newCode = `${nextYear}-${String(nextYear + 1).slice(-2)}`;
            this.state.salesFiscalYear = newCode;
            this.state.salesRangeOffset = 0;
            this.state.scrubTooltip.visible = false;
            this.loadSalesTrendRange(12, 0);
        } else {
            if ((this.state.salesRangeOffset || 0) <= 0) return; // Cannot go past current
            this.state.salesRangeOffset = (this.state.salesRangeOffset || 0) - 1;
            this.state.scrubTooltip.visible = false;
            this.loadSalesTrendRange(this.state.salesRangeMonths, this.state.salesRangeOffset);
        }
    }

    onBarScrub(e, m) {
        const col = e.currentTarget;
        const pill = col.querySelector('.crm-bar-pill');
        const valLbl = col.querySelector('.crm-bar-val-lbl');
        const tooltip = col.parentElement.querySelector('.crm-bar-tooltip');

        if (!pill || !tooltip) return;

        if (valLbl) valLbl.style.opacity = '0';
        pill.style.transition = 'none';

        const rect = col.getBoundingClientRect();
        const parentRect = col.parentElement.getBoundingClientRect();
        const trackHeight = Math.max(80, rect.height - 35);
        const relY = Math.max(0, Math.min(trackHeight, rect.bottom - 22 - e.clientY));
        const ratio = Math.max(0.03, Math.min(1, relY / trackHeight));
        const currentDay = Math.min(m.days, Math.max(1, Math.round(ratio * m.days)));

        pill.style.height = (ratio * m.heightPct) + '%';

        const leftPos = col.offsetLeft + (col.offsetWidth / 2);
        const topPos = Math.max(8, (rect.bottom - parentRect.top) - (ratio * (rect.height - 40)) - 36);

        tooltip.style.display = 'flex';
        tooltip.style.left = leftPos + 'px';
        tooltip.style.top = topPos + 'px';

        let dayHeader = m.label;
        let dayValue = Math.round(ratio * m.total);

        if (m.dayTotals && m.wStart) {
            // Week bar scrubbing: shows date e.g. Day 3 (10-09)
            const targetDate = new Date(m.wStart);
            targetDate.setDate(targetDate.getDate() + (currentDay - 1));
            const dayKey = `${targetDate.getFullYear()}-${String(targetDate.getMonth() + 1).padStart(2, "0")}-${String(targetDate.getDate()).padStart(2, "0")}`;
            const indianDayDate = `${String(targetDate.getDate()).padStart(2, "0")}-${String(targetDate.getMonth() + 1).padStart(2, "0")}`;
            const realDayRevenue = m.dayTotals[dayKey] !== undefined ? m.dayTotals[dayKey] : 0;
            dayHeader = `Day ${currentDay} (${indianDayDate})`;
            dayValue = realDayRevenue;
        } else if (m.fullMonth) {
            // Month bar scrubbing: shows only day e.g. Aug · Day 13/31
            const totalDays = m.days || 31;
            dayHeader = `${m.label} · Day ${currentDay}/${totalDays}`;
            dayValue = Math.round(ratio * m.total);
        } else if (m.tooltipLabel) {
            dayHeader = m.days > 1 ? `${m.tooltipLabel} · Day ${currentDay}/${m.days}` : m.tooltipLabel;
        } else if (m.days > 1) {
            dayHeader = `${m.label} · Day ${currentDay}/${m.days}`;
        }

        const formattedVal = this.fmt(dayValue);
        if (m.days === 1) {
            // For single day bar (e.g. Thu 03): date is already right on the bar label below, show only amount in tooltip
            tooltip.innerHTML = `<strong>${formattedVal}</strong>`;
        } else {
            tooltip.innerHTML = `<span>${dayHeader}</span><strong>${formattedVal}</strong>`;
        }
    }

    onBarLeave(e, m) {
        const col = e.currentTarget;
        const pill = col.querySelector('.crm-bar-pill');
        const valLbl = col.querySelector('.crm-bar-val-lbl');
        const tooltip = col.parentElement.querySelector('.crm-bar-tooltip');

        if (pill) {
            pill.style.transition = 'height 0.7s cubic-bezier(0.34, 1.56, 0.64, 1)';
            pill.style.height = m.heightPct + '%';
        }
        if (tooltip) {
            tooltip.style.display = 'none';
        }
        if (valLbl) {
            valLbl.style.opacity = '1';
        }
    }

    openMonthlyWon(m) {
        if (!this.state.isAdmin && !this.state.canViewLeadQuote) {
            this.showAccessDenied("Quotations & Deals");
            return;
        }
        let domain = [
            "|",
            ["x_quote_stage", "=", "won"],
            ["state", "in", ["sale", "done"]]
        ];
        let title = m.label || "Orders";

        if (m.startDt && m.endDt) {
            domain.push(["date_order", ">=", m.startDt]);
            domain.push(["date_order", "<=", m.endDt]);
            title = m.label;
        } else if (m.fullDay) {
            domain.push(["date_order", ">=", m.fullDay + " 00:00:00"]);
            domain.push(["date_order", "<=", m.fullDay + " 23:59:59"]);
            title = m.label;
        } else if (m.fullMonth) {
            const [yr, mo] = m.fullMonth.split("-").map(Number);
            const monthNames = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
            const lastDay = new Date(yr, mo, 0).getDate();
            const startStr = `${m.fullMonth}-01 00:00:00`;
            const endStr = `${m.fullMonth}-${String(lastDay).padStart(2, "0")} 23:59:59`;
            domain.push(["date_order", ">=", startStr]);
            domain.push(["date_order", "<=", endStr]);
            title = `${monthNames[mo - 1]} ${yr}`;
        }
        this.go({
            type: "ir.actions.act_window",
            name: title,
            res_model: "sale.order",
            views: [[false, "list"], [false, "form"]],
            domain: domain,
            target: "current"
        });
    }

    openComplaintList(type, title = "Service Tickets") {
        if (!this.state.isAdmin && !this.state.canViewTicket) {
            this.showAccessDenied("Service Tickets");
            return;
        }
        const domainMap = {
            breakdown: [["complaint_type", "=", "breakdown"]],
            pm: [["complaint_type", "=", "pm"]],
            preventive: [["complaint_type", "=", "pm"]],
            free_call: [["complaint_type", "=", "free_call"]],
            installation: ["|", ["complaint_type", "=", "installation"], ["complaint_type_id.name", "=ilike", "Installation"]],
        };
        const titleMap = {
            breakdown: "Breakdown",
            pm: "PM",
            preventive: "PM",
            free_call: "Free Call",
            installation: "Installation",
        };
        const domain = domainMap[type] || [];
        const cleanTitle = titleMap[type] || title;
        this.openServiceTicketList(domain, cleanTitle);
    }

    openProductMaster() {
        if (!this.state.isAdmin && !this.state.canViewProduct) {
            this.showAccessDenied("Products");
            return;
        }
        this.actionService.doAction({
            type: "ir.actions.act_window",
            name: "Product Master",
            res_model: "product.template",
            view_mode: "kanban,list,form",
            views: [[false, "kanban"], [false, "list"], [false, "form"]],
            target: "current",
            context: { search_default_filter_to_sell: 1 },
        });
    }


    openAmcRenewalList(type, title = "AMC Renewals") {
        if (!this.state.isAdmin && !this.state.canViewAmc) {
            this.showAccessDenied("AMC Contracts");
            return;
        }
        let domain = [];
        const today = new Date();
        const fmtDate = (d) => d.toISOString().split('T')[0];

        let cleanTitle = title;
        if (type === 'expired') {
            cleanTitle = "Expired";
            domain = ["|", ["contract_status", "=", "expired"], "&", ["contract_status", "in", ["active", "renewed"]], ["contract_end_date", "<", fmtDate(today)]];
        } else if (type === '30') {
            cleanTitle = "< 30 Days";
            const target = new Date();
            target.setDate(today.getDate() + 30);
            domain = [["contract_status", "in", ["active", "renewed"]], ["contract_end_date", ">=", fmtDate(today)], ["contract_end_date", "<=", fmtDate(target)]];
        } else if (type === '60') {
            cleanTitle = "30–60 Days";
            const start = new Date();
            start.setDate(today.getDate() + 31);
            const target = new Date();
            target.setDate(today.getDate() + 60);
            domain = [["contract_status", "in", ["active", "renewed"]], ["contract_end_date", ">=", fmtDate(start)], ["contract_end_date", "<=", fmtDate(target)]];
        } else if (type === 'secure') {
            cleanTitle = "> 60 Days";
            const minDate = new Date();
            minDate.setDate(today.getDate() + 60);
            domain = ["|", ["contract_end_date", "=", false], ["contract_end_date", ">", fmtDate(minDate)], ["contract_status", "in", ["active", "renewed"]]];
        }

        this.openAmcList(domain, cleanTitle);
    }

    openLowStockRegistry() {
        if (!this.state.isAdmin && !this.state.canViewProduct) {
            this.showAccessDenied("Products");
            return;
        }
        this.openLowStockFiltered();
    }

    openLowStockFiltered() {
        if (!this.state.isAdmin && !this.state.canViewProduct) {
            this.showAccessDenied("Products");
            return;
        }
        this.go({
            type: "ir.actions.act_window",
            name: "Low Stock",
            res_model: "crm.product.stock",
            views: [[false, "list"], [false, "form"]],
            domain: [["stock_status", "=", "low_stock"]],
            target: "current"
        });
    }

    openOutOfStockFiltered() {
        if (!this.state.isAdmin && !this.state.canViewProduct) {
            this.showAccessDenied("Products");
            return;
        }
        this.go({
            type: "ir.actions.act_window",
            name: "Out of Stock",
            res_model: "crm.product.stock",
            views: [[false, "list"], [false, "form"]],
            domain: [["stock_status", "=", "out_of_stock"]],
            target: "current"
        });
    }

    openUnclassifiedLeads() {
        if (!this.state.unclassifiedCount) return;
        const cd = this.state.selectedCompanies.length ? ["|", ["company_id", "=", false], ["company_id", "in", this.state.selectedCompanies]] : [];
        this.go({
            type: "ir.actions.act_window",
            name: "Unclassified Leads",
            res_model: "crm.lead",
            views: [[false, "list"], [false, "form"]],
            domain: [["active", "=", true], ["x_customer_type", "=", false], ...cd],
            context: {
                allowed_company_ids: this.state.selectedCompanies,
                search_default_assigned_to_me: 0,
                search_default_my_leads: 0,
            }
        });
    }

    openQuadrantLeads(quadrantKey, quadrantName) {
        const cd = this.state.selectedCompanies.length ? ["|", ["company_id", "=", false], ["company_id", "in", this.state.selectedCompanies]] : [];
        this.go({
            type: "ir.actions.act_window",
            name: quadrantName + " Leads",
            res_model: "crm.lead",
            views: [[false, "list"], [false, "form"]],
            domain: [["active", "=", true], ["x_customer_type", "=", quadrantKey], ...cd],
            context: {
                allowed_company_ids: this.state.selectedCompanies,
                search_default_assigned_to_me: 0,
                search_default_my_leads: 0,
            }
        });
    }

    openDiscountQuotes(tierKey, tierTitle) {
        const cd = this.state.selectedCompanies.length ? ["|", ["company_id", "=", false], ["company_id", "in", this.state.selectedCompanies]] : [];
        const tierData = this.state.quoteDiscount?.tiers?.[tierKey];
        let idDomain = [];
        if (tierKey === 'all_discounted') {
            const allDiscIds = [
                ...(this.state.quoteDiscount?.tiers?.small_disc?.ids || []),
                ...(this.state.quoteDiscount?.tiers?.med_disc?.ids || []),
                ...(this.state.quoteDiscount?.tiers?.heavy_disc?.ids || []),
            ];
            idDomain = [["id", "in", allDiscIds.length ? allDiscIds : [0]]];
        } else if (tierData && tierData.ids) {
            idDomain = [["id", "in", tierData.ids.length ? tierData.ids : [0]]];
        }

        this.go({
            type: "ir.actions.act_window",
            name: (tierTitle || "Quotes") + " Deals",
            res_model: "sale.order",
            views: [[false, "list"], [false, "form"]],
            domain: [["state", "!=", "cancel"], ...idDomain, ...cd],
            context: {
                allowed_company_ids: this.state.selectedCompanies,
                search_default_assigned_to_me: 0,
                search_default_my_leads: 0,
            }
        });
    }

    openInsightsComingSoon(ev) {
        if (ev) {
            ev.preventDefault();
            ev.stopPropagation();
        }
        this.actionService.doAction({
            type: "ir.actions.client",
            tag: "crm_analytics_dashboard",
            target: "current",
        });
    }

    get filteredSearchActions() {
        const q = (this.state.globalSearchQuery || "").trim().toLowerCase();
        if (q.length < 2) return [];
        const adm = this.state.isAdmin;
        const cp = this.state.createPerms || {};
        const actions = [
            // Create Actions (controlled by Create access)
            { key: "create_lead", label: "Create Lead", icon: "fa fa-plus-circle", show: adm || cp.lead, run: () => this.newLead() },
            { key: "create_quote", label: "Create Quotation", icon: "fa fa-plus-circle", show: adm || cp.lead, run: () => this.go({ type: "ir.actions.act_window", res_model: "sale.order", views: [[false, "form"]], target: "current" }) },
            { key: "create_customer", label: "Create Customer", icon: "fa fa-plus-circle", show: adm || cp.customer, run: () => this.go({ type: "ir.actions.act_window", res_model: "res.partner", views: [[false, "form"]], target: "current", context: { default_is_company: true } }) },
            { key: "create_equipment", label: "Create Equipment", icon: "fa fa-plus-circle", show: adm || cp.equipment, run: () => this.go({ type: "ir.actions.act_window", res_model: "equipment.master", views: [[false, "form"]], target: "current" }) },
            { key: "create_ticket", label: "Create Service Ticket", icon: "fa fa-plus-circle", show: adm || cp.ticket, run: () => this.newServiceTicket() },
            { key: "create_amc", label: "Create AMC", icon: "fa fa-plus-circle", show: adm || cp.amc, run: () => this.createAmc() },
            { key: "create_product", label: "Create Product", icon: "fa fa-plus-circle", show: adm || cp.product, run: () => this.go({ type: "ir.actions.act_window", res_model: "product.template", views: [[false, "form"]], target: "current" }) },
            { key: "create_stock", label: "Create Product Stock", icon: "fa fa-plus-circle", show: adm || cp.product_stock, run: () => this.go({ type: "ir.actions.act_window", res_model: "crm.product.stock", views: [[false, "form"]], target: "current" }) },
            { key: "create_exhibition", label: "Create Exhibition Contact", icon: "fa fa-plus-circle", show: adm || cp.exhibition, run: () => this.go({ type: "ir.actions.act_window", res_model: "exhibition.contact", views: [[false, "form"]], target: "current" }) },
            { key: "create_task", label: "Create Task", icon: "fa fa-plus-circle", show: adm || this.state.canAssignTask, run: () => this.go({ type: "ir.actions.act_window", res_model: "crm.task.management", views: [[false, "form"]], target: "current" }) },
            { key: "create_todo", label: "Create To Do", icon: "fa fa-plus-circle", show: true, run: () => this.go({ type: "ir.actions.act_window", res_model: "crm.personal.todo", views: [[false, "form"]], target: "current" }) },
            // Menu / List Actions (controlled by View access)
            { key: "menu_customers", label: "Customers", icon: "fa fa-users", show: adm || this.state.canViewCustomer, run: () => this.openContacts() },
            { key: "menu_equipment", label: "Equipment Master", icon: "fa fa-wrench", show: adm || this.state.canViewEquipment, run: () => this.openEquipment() },
            { key: "menu_tickets", label: "Service Tickets", icon: "fa fa-ticket", show: adm || this.state.canViewTicket, run: () => this.openServiceTickets() },
            { key: "menu_amc", label: "AMC Contracts", icon: "fa fa-file-text-o", show: adm || this.state.canViewAmc, run: () => this.openAmcContracts() },
            { key: "menu_product", label: "Product Master", icon: "fa fa-tags", show: adm || this.state.canViewProduct, run: () => this.openProductMaster() },
            { key: "menu_stock", label: "Product Stock", icon: "fa fa-cubes", show: adm || this.state.canViewProductStock, run: () => this.openProductStock() },
            { key: "menu_exhibition", label: "Exhibition Database", icon: "fa fa-address-card-o", show: adm || this.state.canViewExhibition, run: () => this.openExhibition() },
            { key: "menu_tasks", label: "Task Management", icon: "fa fa-tasks", show: true, run: () => this.openTaskManagement() },
            { key: "menu_todo", label: "To Do List", icon: "fa fa-check-square-o", show: true, run: () => this.openPersonalTodo() },
            { key: "menu_users", label: "Users", icon: "fa fa-user-circle", show: adm, run: () => this.openUsers() },
        ];
        return actions.filter((a) => a.show && a.label.toLowerCase().includes(q));
    }

    onGlobalSearchInput(ev) {
        const val = ev.target.value || "";
        this.state.globalSearchQuery = val;
        if (this._gsTimer) clearTimeout(this._gsTimer);
        if (val.trim().length < 2) {
            this.state.globalSearchOpen = false;
            this.state.globalSearchResults = [];
            return;
        }
        this.state.globalSearchOpen = true;
        this.state.globalSearchLoading = true;
        this._gsTimer = setTimeout(() => this.runGlobalSearch(val.trim()), 300);
    }

    onGlobalSearchFocus() {
        if ((this.state.globalSearchQuery || "").trim().length >= 2) {
            this.state.globalSearchOpen = true;
        }
    }

    async runGlobalSearch(query) {
        try {
            const res = await rpc("/web/dataset/call_kw", {
                model: "crm.lead",
                method: "global_search",
                args: [query, this.state.selectedCompanies || []],
                kwargs: {},
            });
            if (this.state.globalSearchQuery.trim() === query) {
                this.state.globalSearchResults = (res && res.results) || [];
                this.state.createPerms = (res && res.create_perms) || {};
            }
        } catch (e) {
            console.error("GLOBAL SEARCH ERROR:", e);
            this.state.globalSearchResults = [];
        } finally {
            this.state.globalSearchLoading = false;
        }
    }

    clearGlobalSearch() {
        this.state.globalSearchQuery = "";
        this.state.globalSearchResults = [];
        this.state.globalSearchOpen = false;
    }

    runGlobalSearchAction(act) {
        this.clearGlobalSearch();
        act.run();
    }

    openGlobalSearchRecord(model, resId) {
        this.clearGlobalSearch();
        this.go({
            type: "ir.actions.act_window",
            res_model: model,
            res_id: resId,
            views: [[false, "form"]],
            target: "current",
        });
    }
}
registry.category("actions").add("crm_dashboard", CrmDashboard);
export default CrmDashboard;

