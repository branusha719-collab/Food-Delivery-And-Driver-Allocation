// Mirrors fastapi-backend/app/utils/order_status.py. Change here only if the backend enum changes.
export const STATUS = {
  PLACED: "PLACED",
  ACCEPTED: "RESTAURANT_ACCEPTED",
  PREPARING: "PREPARING",
  READY: "READY",
  DRIVER_ASSIGNED: "DRIVER_ASSIGNED",
  PICKED_UP: "PICKED_UP",
  DELIVERED: "DELIVERED",
  REJECTED: "REJECTED",
  CANCELLED: "CANCELLED",
};

export const STATUS_LABEL = {
  [STATUS.PLACED]: "New",
  [STATUS.ACCEPTED]: "Accepted",
  [STATUS.PREPARING]: "Preparing",
  [STATUS.READY]: "Ready for pickup",
  [STATUS.DRIVER_ASSIGNED]: "Driver assigned",
  [STATUS.PICKED_UP]: "Picked up",
  [STATUS.DELIVERED]: "Delivered",
  [STATUS.REJECTED]: "Rejected",
  [STATUS.CANCELLED]: "Cancelled",
};

// The restaurant role owns only these transitions (the backend state machine enforces them too).
export const RESTAURANT_ACTIONS = {
  [STATUS.PLACED]: [
    { label: "Accept order", to: STATUS.ACCEPTED, tone: "primary" },
    { label: "Reject", to: STATUS.REJECTED, tone: "danger", confirm: true },
  ],
  [STATUS.ACCEPTED]: [
    { label: "Start preparing", to: STATUS.PREPARING, tone: "primary" },
  ],
  [STATUS.PREPARING]: [
    { label: "Mark ready", to: STATUS.READY, tone: "primary" },
  ],
};

export const ALL_STATUSES = Object.values(STATUS);
export const IN_PROGRESS = [STATUS.PLACED, STATUS.ACCEPTED, STATUS.PREPARING, STATUS.READY, STATUS.DRIVER_ASSIGNED, STATUS.PICKED_UP];
