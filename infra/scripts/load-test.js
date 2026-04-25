// Blueprint Section 28 — K6 Load Test
import http from 'k6/http';
import { check, sleep } from 'k6';

export const options = {
  stages: [
    { duration: '30s', target: 20 },
    { duration: '1m', target: 50 },
    { duration: '30s', target: 0 },
  ],
  thresholds: {
    http_req_duration: ['p(95)<500'],
    http_req_failed: ['rate<0.01'],
  },
};

export default function () {
  // Test products endpoint
  const productsRes = http.get('http://localhost:3000/api/products');
  check(productsRes, {
    'products status is 200': (r) => r.status === 200,
    'products response time < 200ms': (r) => r.timings.duration < 200,
  });

  sleep(1);

  // Test health endpoint
  const healthRes = http.get('http://localhost:3000/api/health');
  check(healthRes, {
    'health status is 200': (r) => r.status === 200,
  });

  sleep(1);

  // Test order creation
  const orderPayload = JSON.stringify({
    data: {
      uid: `test-${Date.now()}-${Math.random()}`,
      name: `Order-${Date.now()}`,
      amount_total: 25000,
      amount_paid: 25000,
      amount_tax: 0,
      amount_return: 0,
      lines: [[0, 0, { product_id: 1, qty: 1, price_unit: 25000 }]],
      statement_ids: [[0, 0, { amount: 25000, payment_method_id: 1 }]],
      pos_session_id: 1,
      creation_date: new Date().toISOString(),
    },
  });

  const orderRes = http.post('http://localhost:3000/api/orders', orderPayload, {
    headers: { 'Content-Type': 'application/json' },
  });

  check(orderRes, {
    'order status is 200': (r) => r.status === 200,
    'order response time < 500ms': (r) => r.timings.duration < 500,
  });

  sleep(2);
}
