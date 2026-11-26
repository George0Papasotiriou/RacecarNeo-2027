"""
MIT BWSI Autonomous RACECAR
GNU General Public License v3.0
racecar-neo-outreach-labs

File Name: lab_c.py

Title: Lab C - RACECAR Controller

Author: [PLACEHOLDER] << [Write your name or team name here]

Purpose: Using a Python script and the data polled from the controller module,
write code to replicate a manual control scheme for the RACECAR. Gain a mastery
in using conditional statements, controller functions and an understanding in the
rc.drive.set_speed_angle() function. Complete the lines of code under the #TODO indicators 
to complete the lab.

Expected Outcome: When the user runs the script, they are able to control the RACECAR
using the following keys:
- When the right trigger is pressed, the RACECAR drives forward
- When the left trigger is pressed, the RACECAR drives backward
- When the left joystick's x-axis has a value of greater than 0.5, the RACECAR's wheels turns to the right
- When the left joystick's x-axis has a value of less than -0.5, the RACECAR's wheels turns to the left
- When the "A" button is pressed, increase the speed (speed_offset) and print the current speed to the terminal window
- When the "B" button is pressed, reduce the speed (speed_offset) and print the current speed to the terminal window
- When the "X" button is pressed, increase the turning angle (angle_offset) and print the current turning angle to the terminal window
- When the "Y" button is pressed, reduce the turning angle (angle_offset) and print the current turning angle to the terminal window
"""

########################################################################################
# Imports
########################################################################################

import os
import sys

# Built from this file's location, so it works from any folder: in a folder nested inside
# labs/ the relative path is [1, ../../library]; directly in labs/ it is [0, ../library].
sys.path.insert(1, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'library'))
import racecar_core

########################################################################################
# Global variables
########################################################################################

rc = racecar_core.create_racecar()

# Declare any global variables here
global speed
global angle
global speed_offset
global angle_offset

########################################################################################
# Functions
########################################################################################

# [FUNCTION] The start function is run once every time the start button is pressed
def start():
    global speed
    global angle
    global speed_offset
    global angle_offset

    speed = 0.0 # The initial speed is at 0.0
    angle = 0.0 # The initial turning angle away from the center is at 0.0
    speed_offset = 0.5 # The initial speed offset is 0.5 (can go up to 1.0)
    angle_offset = 0.5 # The initial angle offset is 0.5 (can go up to 1.0)

    # This tells the car to begin at a standstill
    rc.drive.stop()

# [FUNCTION] After start() is run, this function is run once every frame (ideally at
# 60 frames per second or slower depending on processing speed) until the back button
# is pressed  
def update():
    global speed
    global angle
    global speed_offset
    global angle_offset
    
    # TODO Part 1: Modify the following conditional statement such that when the
    # right trigger is pressed, the RACECAR moves forward at the designated speed (speed_offset).
    # when the left trigger is pressed, the RACECAR moves backward at the designated speed.
    if rc.controller.get_trigger(rc.controller.Trigger._____) > _____:
        speed = _____
    elif rc.controller.get_trigger(rc.controller.Trigger._____) > _____:
        speed = _____
    else:
        speed = 0
      
    # TODO Part 2: Modify the following conditional statement such that when the value of the
    # left joystick's x-axis is greater than 0.5, the RACECAR's wheels turn right (by angle_offset).
    # When the value of the left joystick's x-axis is less than -0.5, the RACECAR's wheels turn left.
    (x, y) = rc.controller.get_joystick(rc.controller.Joystick._____)
    if x > 0.5:
        angle = _____
    elif x < -0.5:
        angle = -_____
    else:
        angle = 0

    # TODO Part 3: Write a conditional statement such that when the "A" button is pressed,
    # increase the speed of the RACECAR (speed_offset). When the "B" button is pressed, decrease
    # it. Keep speed_offset between 0.0 and 1.0. Print the current speed of the RACECAR to the
    # terminal window.

    # TODO Part 4: Write a conditional statement such that when the "X" button is pressed,
    # increase the turning angle of the RACECAR (angle_offset). When the "Y" button is pressed,
    # decrease it. Keep angle_offset between 0.0 and 1.0. Print the current turning angle
    # of the RACECAR to the terminal window.

    # Send the speed and angle values to the RACECAR. The library stops the program with an
    # AssertionError if a value is outside [-1.0, 1.0], so they are clamped here as a safety
    # net (keep this line as it is; Parts 3 and 4 should still keep the offsets in range).
    rc.drive.set_speed_angle(max(-1.0, min(1.0, speed)), max(-1.0, min(1.0, angle)))

########################################################################################
# DO NOT MODIFY: Register start and update and begin execution
########################################################################################

if __name__ == "__main__":
    rc.set_start_update(start, update)
    rc.go()
