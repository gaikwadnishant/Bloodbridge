self.addEventListener('push', event => {
	let body = 'New notification';
	try {
		if (event.data) {
			body = event.data.text();
		}
	} catch (e) {}
	event.waitUntil(
		self.registration.showNotification('BloodBridge', {
			body,
			icon: '/logo_final.png',
			badge: '/logo_final.png',
		})
	);
});

self.addEventListener('notificationclick', event => {
	event.notification.close();
	event.waitUntil(
		clients.matchAll({ type: 'window', includeUncontrolled: true }).then(clientList => {
			for (const client of clientList) {
				if ('focus' in client) return client.focus();
			}
			if (clients.openWindow) return clients.openWindow('/dashboard.html');
		})
	);
});

