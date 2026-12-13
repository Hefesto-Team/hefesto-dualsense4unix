/* [recorte do teste: linhas do fonte omitidas aqui] */
	timeout_destroy_func_t destroy;
	unsigned int timeout;
	void *user_data;
};

static void timeout_callback(int id, void *user_data)
{
	struct timeout_data *data = user_data;

	if (data->func(data->user_data) &&
			!mainloop_modify_timeout(data->id, data->timeout))
		return;

	mainloop_remove_timeout(data->id);
/* [recorte do teste: linhas do fonte omitidas aqui] */
	if (data->destroy)
		data->destroy(data->user_data);

	free(data);
}

/* [recorte do teste: linhas do fonte omitidas aqui] */
