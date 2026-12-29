import { orderCode, statusLabel } from './order';

const STATUS = /\b(PLACED|RESTAURANT_ACCEPTED|PREPARING|READY|DRIVER_ASSIGNED|PICKED_UP|DELIVERED|REJECTED|CANCELLED)\b/g;
const lower = (status) => statusLabel(status).toLowerCase();

/** Replies can carry raw order ids and status codes. Write them the way the rest of the app does. */
export const tidyAnswer = (text) => String(text || '')
  .replace(/\{((?:\s*'[A-Z_]+':\s*\d+,?)+)\s*\}/g, (_, counts) =>
    [...counts.matchAll(/'([A-Z_]+)':\s*(\d+)/g)].map(([, status, count]) => `${count} ${lower(status)}`).join(', '))
  .replace(STATUS, lower)
  .replace(/\b[a-f\d]{24}\b/gi, orderCode)
  .replace(/\b(\d+) (available menu item|menu item|item|order)\(s\)/g, (_, n, noun) => `${n} ${noun}${n === '1' ? '' : 's'}`)
  .replace(/Your authorized account scope shows (\d+ orders?) with status counts ([^.]*)\./, (_, total, counts) =>
    `Your account shows ${total}${counts ? `: ${counts}` : ''}.`)
  .trim();

const ABOUT_ORDERS = /\b(orders?|deliver\w*|arriv\w*|late|track\w*|driver)\b/i;

/** The last three questions and answers, so the assistant understands follow-up questions. */
export const recentTurns = (messages) => messages.flatMap((message, index) => {
  const question = messages[index - 1];
  return message.from === 'reply' && question?.from === 'user'
    ? [{ question: question.text, answer: message.text.slice(0, 2000) }] : [];
}).slice(-3);

/** Three starting questions that fit the page the person is on. */
export const suggestionsFor = ({ orderId, restaurantId }) => {
  if (orderId) return ['Where is my order?', 'When will it arrive?', 'What did I order?'];
  if (restaurantId) return ["What's on the menu here?", 'Which dishes are vegetarian?', 'How is this restaurant rated?'];
  return ['Where is my latest order?', 'Which restaurants are open now?', 'How many orders have I placed?'];
};

/** The page adds context, except that a question about "my orders" shouldn't be limited to one menu. */
export const contextFor = (question, { orderId, restaurantId }) => {
  if (orderId) return { orderId };
  if (restaurantId && !ABOUT_ORDERS.test(question)) return { restaurantId };
  return {};
};

/** Orders worth linking to under a reply about orders. */
export const orderLinks = (question, facts, currentOrderId) => {
  if (currentOrderId || !ABOUT_ORDERS.test(question)) return [];
  return (facts?.scopedOrderSummary?.recentOrders || []).slice(0, 3).map((order) => ({
    id: order.orderId, code: orderCode(order.orderId), restaurant: order.restaurantName, status: statusLabel(order.status),
  }));
};
