"""Install transactional report storage and replace legacy raw-event queries."""


def execute():
    from factory_management.uqqc.report_schema import ensure

    ensure()
