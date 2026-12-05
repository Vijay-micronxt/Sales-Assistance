from mxt_ai_sales.constants import CONFIG_DOCTYPES

app_name = "mxt_ai_sales"
app_title = "MXT AI Sales"
app_publisher = "MicroNXT Solutions"
app_description = "Industry-agnostic AI sales acquisition configuration for ERPNext"
app_email = ""
app_license = "Proprietary"
required_apps = ["frappe/erpnext"]

after_install = "mxt_ai_sales.install.after_install"
after_migrate = "mxt_ai_sales.install.after_migrate"
before_uninstall = "mxt_ai_sales.install.before_uninstall"
after_uninstall = "mxt_ai_sales.install.after_uninstall"

permission_query_conditions = {
	doctype: "mxt_ai_sales.permissions.config_query_conditions" for doctype in CONFIG_DOCTYPES
}
has_permission = {doctype: "mxt_ai_sales.permissions.config_has_permission" for doctype in CONFIG_DOCTYPES}
