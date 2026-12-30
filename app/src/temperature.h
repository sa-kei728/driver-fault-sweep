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

int temperature_fetch(const struct emul *emul);
int temperature_suspend(const struct emul *emul);
int temperature_resume(const struct emul *emul);

/* The temperature that the driver gives to an application now. */
int temperature_value(const struct emul *emul, int64_t *micro);

/* Fetches the temperature, and gives it. */
int temperature_read(const struct emul *emul, int64_t *micro);

/* Reads the first temperature, and gives the device the second one. */
int temperature_prepare(const struct emul *emul, temperature_set_t set);

/* Gives the device the third temperature, and fetches it. */
int temperature_check(const struct emul *emul, temperature_set_t set);

#endif /* TEMPERATURE_H_ */
