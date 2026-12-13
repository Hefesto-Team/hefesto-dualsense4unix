/* [recorte do teste: linhas do fonte omitidas aqui] */
	unsigned int to_id;
	unsigned int disc_to_id;
	unsigned int add_adv_id;
	GDBusClient *client;
	GDBusProxy *proxy;
	DBusMessage *reg;
/* [recorte do teste: linhas do fonte omitidas aqui] */
{
	struct btd_adv_client *client = data;

	if (client->to_id > 0)
		timeout_remove(client->to_id);

/* [recorte do teste: linhas do fonte omitidas aqui] */

static gboolean client_free_idle_cb(void *data)
{
	client_free(data);

	return FALSE;
}

static void client_release(void *data)
{
	struct btd_adv_client *client = data;
/* [recorte do teste: linhas do fonte omitidas aqui] */

	queue_remove(client->manager->clients, client);

	g_idle_add(client_free_idle_cb, client);

	g_dbus_emit_property_changed(btd_get_dbus_connection(),
				adapter_get_path(client->manager->adapter),
/* [recorte do teste: linhas do fonte omitidas aqui] */
					"Failed to register advertisement");
		queue_remove(client->manager->clients, client);
		g_dbus_client_set_disconnect_watch(client->client, NULL, NULL);
		g_idle_add(client_free_idle_cb, client);

	} else {
		DBusMessageIter iter;
/* [recorte do teste: linhas do fonte omitidas aqui] */
	queue_remove(client->manager->clients, client);
	g_dbus_client_set_disconnect_watch(client->client, NULL, NULL);

	g_idle_add(client_free_idle_cb, client);

	g_dbus_send_message(btd_get_dbus_connection(), reply);

/* [recorte do teste: linhas do fonte omitidas aqui] */
