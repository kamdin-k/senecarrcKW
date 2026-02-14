-- Create Campus Table
CREATE TABLE campuses (
    campus_id INT AUTO_INCREMENT PRIMARY KEY,
    name TEXT NOT NULL
);

-- Create Building Table
CREATE TABLE buildings (
    building_id INT AUTO_INCREMENT PRIMARY KEY,
    campus_id INT NOT NULL,
    name TEXT NOT NULL,
    FOREIGN KEY (campus_id) REFERENCES campuses(campus_id) ON DELETE CASCADE,
    CONSTRAINT unique_name_in_campus UNIQUE (campus_id, name(255))
);

-- Create Room Table
CREATE TABLE rooms (
    room_id INT AUTO_INCREMENT PRIMARY KEY,
    building_id INT NOT NULL,
    name TEXT NOT NULL,
    FOREIGN KEY (building_id) REFERENCES buildings(building_id) ON DELETE CASCADE,
    CONSTRAINT unique_name_in_building UNIQUE (building_id, name(255))
);

-- Create Device Table
CREATE TABLE devices (
    device_id INT AUTO_INCREMENT PRIMARY KEY,
    room_id INT NOT NULL,
    name TEXT NOT NULL,
    ip TEXT NOT NULL,
    FOREIGN KEY (room_id) REFERENCES rooms(room_id) ON DELETE CASCADE,
    CONSTRAINT unique_ip UNIQUE(ip(255))
);

-- Create Users Table
CREATE TABLE users (
    id CHAR(36) PRIMARY KEY DEFAULT (UUID()),
    email TEXT NOT NULL,
    password TEXT NOT NULL,
    full_name TEXT NOT NULL,
    employee_id TEXT NOT NULL,
    admission_date DATETIME DEFAULT CURRENT_TIMESTAMP,
    admission_status ENUM('approved', 'pending', 'rejected') DEFAULT 'pending',
    privileges ENUM('user', 'tech', 'supervisor', 'none') DEFAULT 'none',
    UNIQUE KEY (email(255))
);

-- Insert Campuses
insert into campuses values 
    (1, 'Newnham'),
    (2, 'Seneca @York'),
    (3, 'King'),
    (4, 'Markham');