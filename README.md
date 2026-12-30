<img src="assets/icon.svg" alt="" width="96" align="right">

# Chore Helper for Home Assistant

[![GitHub Release][releases-shield]][releases]
[![Tests][tests-shield]][tests]
[![License][license-shield]](LICENSE)
[![HACS][hacsbadge]][hacs]

This component allows you to set up and manage all of your recurring household chores
in a flexible way using Home Assistant helpers.

This is a maintained fork of [bmcclure/ha-chore-helper](https://github.com/bmcclure/ha-chore-helper)
by Ben McClure.

**This component will set up the following platforms.**

| Platform   | Description                                             |
| ---------- | ------------------------------------------------------- |
| `sensor`   | Contains the state for a single chore                   |
| `calendar` | A calendar with the due dates of all chores             |
| `todo`     | A to-do list with the chores that are due or overdue    |

This helper is very loosely inspired by the way that the Tody app for Android works,
except it is entirely managed within Home Assistant and benefits from the power of
calendars, automations, and sensors.

## Installation

Chore Helper needs Home Assistant 2025.10.0 or later.

### Option 1: HACS (recommended)

[![Open the repository in HACS][my-hacs-badge]][my-hacs]

1. Use the button, or add `https://github.com/beschoenen/ha-chore-helper` to HACS as a
   custom repository of the type "Integration".
2. Download "Chore Helper".

You do not need to restart Home Assistant after the first download. You can add a chore
immediately.

### Option 2: manual

1. Copy the folder `custom_components/chore_helper` to the folder `custom_components` of your
   Home Assistant configuration. Create that folder if it does not exist.
2. Restart Home Assistant.

### Updates

Restart Home Assistant after each update. Python keeps the old version in memory until then,
also if you reload the integration.

## Configuration

[![Add a chore][my-flow-badge]][my-flow]

All configuration is done in the UI.

1. Use the button, or go to "Settings" > "Devices & services" > "Helpers" and select
   "Create helper" > "Chore Helper".
2. Enter the details of the chore and submit the form.

## Scheduling

### Chore Calendar

The Chore Helper component creates a calendar that you can add to your calendar view. This calendar will show all of your chores and their due dates. You can also use this calendar to create automations that trigger when a chore is due. For example, you could create an automation that sends you a notification when a chore is due.

The calendar estimates future due dates beyond the next one, which are accurate for "every" tasks but will likely change for "after" tasks depending on when you complete prior chores, as you'll see in the next section.

### To-do List

The to-do list `todo.chores` contains the chores that are due today or overdue. Check a chore in the list to complete it. The state of the list is the number of these chores. Add the list to a dashboard with the standard to-do list card:

```yaml
type: todo-list
entity: todo.chores
```

You can rename or disable the to-do list and the calendar in their entity settings.

### Every vs After

Chores that schedule themselves use the prefix of either "after" or "every", and the distinction may seem slight but it can make a big difference in your chore schedule.

Chores that use the "every" prefix are always scheduled based on your start date of the chore. For example, if you start a monthly chore in January and you choose a period of 6 months, then your chore will always be in January and July. If you complete the chore in March, your next due date will still be in July because that is 6 months from the previous due date.

This is perfect for chores that depend on happening on certain days/weeks/months/years, but it's not ideal for many common chores. If you just cleaned the oven 3 days ago, but today is your scheduled oven cleaning day, you're likely not going to clean the oven again. If it's a monthly chore, then you probably aren't going to clean it for another month, right?

That's where the "after" prefix comes in. With an "after" chore, once you've completed it at least one time, it's then always scheduled based on the date you last completed it. Let's take the same example from last time: you start a monthly chore in January and choose a period of 6 months. If you complete the chore in March, then your next due date will be in September, and not July.

"After" chores are perfect for most types of cleaning. Even cleaning chores that should only happen during certain seasons work well with "after" periods because you can choose starting and ending months that will always be in effect. For example, you could configure a chore to mow the lawn every 2 weeks on Saturday between the months of April and November, and the next chore will always be on the Saturday that occurs at least 2 weeks since you last mowed the lawn.

### Time Period Options

The time periods are daily, weekly, monthly, yearly, and no schedule. All of the options except "No schedule" allow entering a numeric period of the selected units (e.g. 7 days, 1 week, 6 months, etc...). The time periods other than yearly and "No schedule" can also be configured with starting and ending months each year. Chores without a schedule do not get any due dates automatically. Use the `chore_helper.add_date` action to make them due, for example when an appliance finishes.

Daily chores simply get scheduled to occur every day, or every N days.

Weekly chores can be scheduled to occur on certain days of the week, or the weekdays can be left blank if you just want it to happen every 2 weeks regardless of the day.

Monthly chores can be scheduled in several ways based on the options you choose:
- On a certain day each due month
- On the Nth chosen weekday of the month
- On the chosen weekday of the Nth week of the month
- With none of the options chosen, it will simply be due on the first possible day of the next due month

Yearly chores are scheduled to occur on a certain day and month each year, or every N years.

### Notes

A chore can have notes, for example which product to use. The notes are an attribute of the chore and the description of its calendar events.

### Chore Attributes

The main state value for a chore is the number of days until (or since) the next due date. If the due date is in the future, the number will be positive. If the due date is in the past, the number will be negative. If the due date is today, the number will be 0. You can choose different icons for future chores, chores due tomorrow, chores due today, and overdue chores.

The other attributes are the next due date, the last completed date, whether the chore is overdue, and the number of days overdue.

## Services

### chore_helper.complete

This service can be called to mark a chore as completed. It will automatically schedule the next due date for the chore, and adjust future due dates if necessary (e.g. when scheduling "after" chores).

| Service Data Attribute | Optional | Description                                                                             |
| ---------------------- | -------- | --------------------------------------------------------------------------------------- |
| `entity_id`            | No       | The entity ID of the chore or chores to complete.                                       |
| `last_completed`       | Yes      | The date the chore was last completed. If not specified, the current date will be used. |

### chore_helper.add_date

This service can be called to add a due date to a chore manually. This is useful for chores that don't have any due dates scheduled automatically. An added date stays due until the chore is completed on or after that date.

| Service Data Attribute | Optional | Description                                                |
| ---------------------- | -------- | ---------------------------------------------------------- |
| `entity_id`            | No       | The entity ID of the chore or chores to add a due date to. |
| `date`                 | No       | The date the chore is due.                                 |

### chore_helper.offset_date

This service can be called to offset the next due date of a chore. This will only affect the next due date for "every" chores, but will affect all future due dates for "after" chores since they are fluid and based on the previous date.

| Service Data Attribute | Optional | Description                                                                     |
| ---------------------- | -------- | ------------------------------------------------------------------------------- |
| `entity_id`            | No       | The entity ID of the chore or chores to offset the due date of.                 |
| `offset`               | No       | The number of days to offset the due date by. This can be positive or negative. |
| `date`                 | Yes      | The date of the chore to offset, or the next due date if blank.                 |

### chore_helper.remove_date

This service can be called to remove a chore date (e.g. skip a chore). This removes the next due date if no date is passed. If a date is passed, it will remove the due date that matches the date passed. Even if no due date currently matches, the removal will persist so that if a due date is added that matches the date passed, it will be removed as well.

| Service Data Attribute | Optional | Description                                                     |
| ---------------------- | -------- | --------------------------------------------------------------- |
| `entity_id`            | No       | The entity ID of the chore or chores to add a due date to.      |
| `date`                 | Yes      | The date of the chore to remove, or the next due date if blank. |

### chore_helper.update_state

This service can be called to update the state of a chore. This is mainly useful for chores with the manual update option. These chores keep their next due date until you call a service, but the number of days still changes each day.

## Contributions are welcome!

If you want to contribute to this please read the [Contribution guidelines](CONTRIBUTING.md)

***

[hacs]: https://hacs.xyz
[hacsbadge]: https://img.shields.io/badge/HACS-Custom-orange.svg?style=for-the-badge
[license-shield]: https://img.shields.io/github/license/beschoenen/ha-chore-helper.svg?style=for-the-badge
[my-flow]: https://my.home-assistant.io/redirect/config_flow_start/?domain=chore_helper
[my-flow-badge]: https://my.home-assistant.io/badges/config_flow_start.svg
[my-hacs]: https://my.home-assistant.io/redirect/hacs_repository/?owner=beschoenen&repository=ha-chore-helper&category=integration
[my-hacs-badge]: https://my.home-assistant.io/badges/hacs_repository.svg
[releases]: https://github.com/beschoenen/ha-chore-helper/releases
[releases-shield]: https://img.shields.io/github/release/beschoenen/ha-chore-helper.svg?style=for-the-badge
[tests]: https://github.com/beschoenen/ha-chore-helper/actions/workflows/test.yml
[tests-shield]: https://img.shields.io/github/actions/workflow/status/beschoenen/ha-chore-helper/test.yml?branch=main&label=tests&style=for-the-badge
