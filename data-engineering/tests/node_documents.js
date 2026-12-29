// Builds records with the Node backend's own models and order service (no database needed).
// Usage: node node_documents.js <path to backend/> <output json file>
const fs = require('fs');
const path = require('path');

const backend = path.resolve(process.argv[2]);
const load = (name) => require(path.join(backend, 'src', name));

const Restaurant = load('models/Restaurant');
const MenuItem = load('models/MenuItem');
const Order = load('models/Order');
const Driver = load('models/Driver');
const menuRepository = load('repositories/menuRepository');
const orderRepository = load('repositories/orderRepository');
const orderService = load('services/orderService');

const placedAt = new Date(Date.now() - 2 * 3600 * 1000);
const restaurant = (name) => new Restaurant({ name, address: 'MG Road', latitude: 12.97, longitude: 77.64 });
const spice = restaurant('Spice');
const bella = restaurant('Bella');
const item = (owner, name, price) =>
  new MenuItem({ restaurantId: owner._id, name, category: 'Mains', price });
const biryani = item(spice, 'Biryani', 34900);
const pizza = item(bella, 'Pizza', 42900);
const driver = new Driver({
  driverId: 'driver-1', name: 'Test', vehicleType: 'BIKE', activeOrders: 0,
  location: { latitude: 12.9, longitude: 77.6 },
});

// Stand in for the database only; pricing and checks are the backend's real code.
menuRepository.findRestaurantById = async () => spice;
menuRepository.findMenuItemsByIds = async (ids) =>
  [biryani, pizza].filter((m) => ids.map(String).includes(String(m._id)));
orderRepository.create = async (data) => {
  const order = new Order(data);
  await order.validate();
  order.createdAt = placedAt;
  order.updatedAt = placedAt;
  return order;
};

const place = (menuItem) => orderService.createOrder({
  customerId: 'customer-101', restaurantId: spice._id, deliveryAddress: '12 Test Street',
  items: [{ menuItemId: String(menuItem._id), quantity: 2 }],
});

(async () => {
  const delivered = await place(biryani);
  Object.assign(delivered, { status: 'DELIVERED', driverId: 'driver-1' });
  delivered.updatedAt = new Date(placedAt.getTime() + 40 * 60 * 1000);
  const wrongRestaurant = await place(pizza); // accepted by the current backend

  const plain = (docs) => docs.map((d) => d.toObject({ virtuals: false }));
  fs.writeFileSync(process.argv[3], JSON.stringify({
    orders: plain([delivered, wrongRestaurant]),
    restaurants: plain([spice, bella]),
    menuitems: plain([biryani, pizza]),
    drivers: plain([driver]),
  }));
  process.exit(0);
})().catch((error) => { console.error(error); process.exit(1); });
