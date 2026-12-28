"""
INTEGRATION POINT FOR THE DRIVER-ALLOCATION TEAMMATE.

Replace the body of select_driver() with the real algorithm. Nothing else needs to change.
"""


def select_driver(order: dict, restaurant: dict, drivers: list[dict]):
    """
    order      : the READY order document
    restaurant : restaurant document (latitude, longitude) - may be None
    drivers    : eligible drivers only (online, available, has capacity,
                 has not rejected this order). Never empty.

    Return the `_id` of the chosen driver, or None to leave the order waiting.
    """
    # PLACEHOLDER, not an allocation algorithm: takes the first eligible driver.
    return drivers[0]["_id"]
