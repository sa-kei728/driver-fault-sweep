#include <errno.h>

#include <zephyr/device.h>
#include <zephyr/drivers/sensor.h>
#include <zephyr/pm/device.h>

#include "temperature.h"

int temperature_fetch(const struct emul *emul)
{
	return sensor_sample_fetch(emul->dev);
}

int temperature_suspend(const struct emul *emul)
{
	return pm_device_action_run(emul->dev, PM_DEVICE_ACTION_SUSPEND);
}

int temperature_resume(const struct emul *emul)
{
	return pm_device_action_run(emul->dev, PM_DEVICE_ACTION_RESUME);
}

int temperature_value(const struct emul *emul, int64_t *micro)
{
	struct sensor_value value = {0};
	int result = sensor_channel_get(emul->dev, SENSOR_CHAN_AMBIENT_TEMP, &value);

	*micro = sensor_value_to_micro(&value);
	return result;
}

int temperature_read(const struct emul *emul, int64_t *micro)
{
	int fetched;
	int result;

	*micro = 0;
	if (!device_is_ready(emul->dev)) {
		return -ENODEV;
	}
	fetched = temperature_fetch(emul);
	result = temperature_value(emul, micro);
	return fetched != 0 ? fetched : result;
}

int temperature_prepare(const struct emul *emul, temperature_set_t set)
{
	int64_t micro;
	int result = set(emul, FIRST_TEMPERATURE);

	if (result == 0) {
		result = temperature_read(emul, &micro);
	}
	if (result == 0 && micro != FIRST_TEMPERATURE) {
		result = -EBADMSG;
	}
	if (result == 0) {
		result = set(emul, SECOND_TEMPERATURE);
	}
	return result;
}

int temperature_check(const struct emul *emul, temperature_set_t set)
{
	int result = set(emul, THIRD_TEMPERATURE);

	return result != 0 ? result : temperature_fetch(emul);
}
