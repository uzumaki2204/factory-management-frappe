"""Index QC inspection events by device for Frappe link checks."""


def execute():
    from factory_management.install import ensure_qc_device_index

    ensure_qc_device_index()
