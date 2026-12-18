package com.vestia.auth.service;

import com.vestia.auth.entity.RoleEntity;
import com.vestia.auth.entity.UserEntity;
import com.vestia.auth.repository.RoleRepository;
import com.vestia.auth.repository.UserRepository;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Transactional;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

@Component
public class AdminAccountBootstrap implements ApplicationRunner {

    private static final Logger logger = LoggerFactory.getLogger(AdminAccountBootstrap.class);

    private final RoleRepository roleRepository;
    private final UserRepository userRepository;
    private final PasswordEncoder passwordEncoder;
    private final String adminEmail;
    private final String adminPassword;
    private final boolean resetPasswordOnStartup;

    public AdminAccountBootstrap(
            RoleRepository roleRepository,
            UserRepository userRepository,
            PasswordEncoder passwordEncoder,
            @Value("${app.admin.email}") String adminEmail,
            @Value("${app.admin.password}") String adminPassword,
            @Value("${app.admin.reset-password-on-startup:false}") boolean resetPasswordOnStartup) {
        this.roleRepository = roleRepository;
        this.userRepository = userRepository;
        this.passwordEncoder = passwordEncoder;
        this.adminEmail = adminEmail.strip().toLowerCase(Locale.ROOT);
        this.adminPassword = adminPassword;
        this.resetPasswordOnStartup = resetPasswordOnStartup;
    }

    @Override
    @Transactional
    public void run(ApplicationArguments args) {
        if (adminEmail.isBlank() && adminPassword.isBlank() && !resetPasswordOnStartup) {
            logger.info("No ADMIN bootstrap credentials configured; existing database accounts remain authoritative.");
            return;
        }
        if (adminEmail.isBlank() || !adminEmail.contains("@") || adminPassword.isBlank()) {
            throw new IllegalStateException("ADMIN_EMAIL and ADMIN_PASSWORD must both be configured for bootstrap.");
        }

        List<RoleEntity> adminRoles = roleRepository.findAllByNameIgnoreCase("ADMIN");
        if (adminRoles.size() > 1) {
            throw new IllegalStateException("The auth.roles table contains duplicate ADMIN roles.");
        }
        RoleEntity adminRole = adminRoles.isEmpty()
                ? roleRepository.save(new RoleEntity("ADMIN", "Administrator"))
                : adminRoles.getFirst();

        var existingAdmin = userRepository.findByEmailIgnoreCase(adminEmail);
        if (existingAdmin.isPresent()) {
            boolean alreadyAdmin = existingAdmin.get().getRoles().stream()
                    .anyMatch(role -> role.getId().equals(adminRole.getId()));
            if (!alreadyAdmin) {
                throw new IllegalStateException(
                        "ADMIN_EMAIL already belongs to a non-admin account; refusing to elevate it.");
            }
            if (resetPasswordOnStartup) {
                existingAdmin.get().updatePasswordHash(passwordEncoder.encode(adminPassword));
                userRepository.save(existingAdmin.get());
                logger.info("Bootstrap ADMIN password reset in PostgreSQL.");
                return;
            }
            logger.info("Bootstrap ADMIN account already exists; database credentials remain authoritative.");
            return;
        }

        userRepository.save(new UserEntity(
                adminEmail,
                passwordEncoder.encode(adminPassword),
                Set.of(adminRole)));
        logger.info("Bootstrap ADMIN account created in PostgreSQL.");
    }
}
