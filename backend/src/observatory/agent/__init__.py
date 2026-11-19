"""Remote probe agent: runs synthetic checks in another region and reports to the central API.

The agent never declares its region: the API attributes measurements to the region the probe
was registered in (``POST /api/v1/admin/probes``).
"""
