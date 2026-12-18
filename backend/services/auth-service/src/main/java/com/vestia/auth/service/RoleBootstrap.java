package com.vestia.auth.service;

import com.vestia.auth.entity.RoleEntity;
import com.vestia.auth.repository.RoleRepository;
import java.util.List;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Transactional;

@Component
public class RoleBootstrap implements ApplicationRunner {

    private static final List<RoleDefinition> ROLES = List.of(
            new RoleDefinition("ADMIN", "Administrator"),
            new RoleDefinition("CATALOG_MANAGER", "Catalog manager"),
            new RoleDefinition("ANALYST", "Analyst"),
            new RoleDefinition("LOGISTICS", "Logistics"),
            new RoleDefinition("SERVICE_ACCOUNT", "Service account"),
            new RoleDefinition("CUSTOMER", "Customer"));

    private final RoleRepository roleRepository;

    public RoleBootstrap(RoleRepository roleRepository) {
        this.roleRepository = roleRepository;
    }

    @Override
    @Transactional
    public void run(ApplicationArguments args) {
        for (RoleDefinition role : ROLES) {
            List<RoleEntity> existingRoles = roleRepository.findAllByNameIgnoreCase(role.name());
            if (existingRoles.size() > 1) {
                throw new IllegalStateException(
                        "The auth.roles table contains duplicate " + role.name() + " roles.");
            }
            if (existingRoles.isEmpty()) {
                roleRepository.save(new RoleEntity(role.name(), role.description()));
            }
        }
    }

    private record RoleDefinition(String name, String description) {
    }
}
