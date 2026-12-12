"""Add composite covering indexes for QC inspection reports."""


def execute():
    from factory_management.install import ensure_qc_report_indexes

    ensure_qc_report_indexes()
