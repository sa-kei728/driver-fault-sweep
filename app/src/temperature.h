/* What all temperature sensors have in common. Only the way to the emulator differs between them. */

#ifndef TEMPERATURE_H_
#define TEMPERATURE_H_

#include <stdint.h>

#include <zephyr/drivers/emul.h>

#define MICRO(celsius) ((int64_t)((celsius) * 1000000))

/* The three differ, because a driver that only gives its old value would pass otherwise. */
#define FIRST_TEMPERATURE  MICRO(20)
#define SECOND_TEMPERATURE MICRO(30)
#define THIRD_TEMPERATURE  MICRO(40)

/* Gives the device a temperature, through the emulator. */
typedef int (*temperature_set_t)(const struct emul *emul, int64_t micro);

/* The temperatures that a device can give, in millionths of a degree. */
struct temperature_range {
	int64_t lowest;
	int64_t highest;
	int64_t step;
};

/* Gives the device a temperature through the interface that most emulators of sensors have. */
int temperature_set_channel(const struct emul *emul, int64_t micro, const struct temperature_range *range);

int temperature_fetch(const struct emul *emul);
int temperature_suspend(const struct emul *emul);
int temperature_resume(const struct emul *emul);

/* The temperature that the driver gives to an application now. */
int temperature_value(const struct emul *emul, int64_t *micro);

/* Fetches the temperature, and gives it. */
int temperature_read(const struct emul *emul, int64_t *micro);

/* Reads the first temperature, and gives the device the second one. */
int temperature_prepare(const struct emul *emul, temperature_set_t set, int64_t first, int64_t second);

/* Gives the device the third temperature, and fetches it. */
int temperature_check(const struct emul *emul, temperature_set_t set);

#endif /* TEMPERATURE_H_ */
