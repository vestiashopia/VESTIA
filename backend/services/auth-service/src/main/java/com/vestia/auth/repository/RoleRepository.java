package com.vestia.auth.repository;

import com.vestia.auth.entity.RoleEntity;
import java.util.List;
import org.springframework.data.jpa.repository.JpaRepository;

public interface RoleRepository extends JpaRepository<RoleEntity, Integer> {

    List<RoleEntity> findAllByNameIgnoreCase(String name);
}
