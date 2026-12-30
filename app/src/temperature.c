#include <errno.h>

#include <zephyr/device.h>
#include <zephyr/drivers/emul_sensor.h>
#include <zephyr/drivers/sensor.h>
#include <zephyr/dsp/types.h>
#include <zephyr/pm/device.h>
#include <zephyr/sys/util.h>

#include "temperature.h"

/* 2 to the power of this is the first whole number that is too high for all of the devices. */
#define Q31_SHIFT 8

int temperature_set_channel(const struct emul *emul, int64_t micro, const struct temperature_range *range)
{
	const struct sensor_chan_spec channel = {.chan_type = SENSOR_CHAN_AMBIENT_TEMP, .chan_idx = 0};
	q31_t value;

	if (micro % range->step != 0 || !IN_RANGE(micro, range->lowest, range->highest)) {
		return -ERANGE;
	}
	value = (q31_t)(micro * (1LL << (31 - Q31_SHIFT)) / MICRO(1));
	return emul_sensor_backend_set_channel(emul, channel, &value, Q31_SHIFT);
}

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

int temperature_prepare(const struct emul *emul, temperature_set_t set, int64_t first, int64_t second)
{
	int64_t micro;
	int result = set(emul, first);

	if (result == 0) {
		result = temperature_read(emul, &micro);
	}
	if (result == 0 && micro != first) {
		result = -EBADMSG;
	}
	if (result == 0) {
		result = set(emul, second);
	}
	return result;
}

int temperature_check(const struct emul *emul, temperature_set_t set)
{
	int result = set(emul, THIRD_TEMPERATURE);

	return result != 0 ? result : temperature_fetch(emul);
}
