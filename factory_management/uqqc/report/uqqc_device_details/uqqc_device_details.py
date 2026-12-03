"""Desk entry point for the UQQC device report."""

from factory_management.uqqc.report_legacy import execute as execute_report


def execute(filters=None):
    return execute_report("device", filters)
