### Added
- **Fees paid through a payment provider** (`catalog-management`, `liferay-microservices`): `FEE_PAYMENT_GUIDE.md` shows how to demo a fee paid in one click. The fee is a product, a microservice is a mock payment provider plugged in as a Liferay payment integration (`commercePaymentIntegration`), and a custom element places the order and sends the buyer to pay it. The order ends up paid, with a transaction code. The microservice guide documents payment integrations.

### Fixed
- **Payment integrations stay reachable** (`liferay-microservices`): the deploy script gives the OAuth application of a payment integration the service container's address, because Liferay calls it from its own container. Before, every payment failed with a connection error.
- **Payment methods survive a Liferay restart** (`liferay-microservices`): Liferay deletes a payment integration's payment method from every channel on each shutdown and redeploy (#393). The deploy script and `--verify` now put it back from the catalog file.
