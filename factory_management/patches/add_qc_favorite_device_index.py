"""Index QC favorites by device for Factory Device link checks."""


def execute():
    from factory_management.install import ensure_qc_favorite_device_index

    ensure_qc_favorite_device_index()
