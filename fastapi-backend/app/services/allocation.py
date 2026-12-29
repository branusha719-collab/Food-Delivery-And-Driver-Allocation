"""
Configurable driver allocation integration point.

Delegates to `app.ml.dispatch.backend_adapter.select_driver_for_backend()`,
preserving FIFO (`drivers[0]["_id"]`) as the default and fallback behavior.
"""
from app.ml.dispatch.backend_adapter import select_driver_for_backend


def select_driver(order: dict, restaurant: dict, drivers: list[dict]):
    """
    order      : the READY order document
    restaurant : restaurant document (latitude, longitude) - may be None
    drivers    : eligible drivers only (online, available, has capacity,
                 has not rejected this order). Never empty.

    Return the `_id` of the chosen driver, or None to leave the order waiting.
    The reason and the scores are left in order["dispatchDecision"], for the assignment record.
    """
    chosen_id, decision = select_driver_for_backend(
        order=order, restaurant=restaurant, drivers=drivers)
    order["dispatchDecision"] = decision
    return chosen_id
